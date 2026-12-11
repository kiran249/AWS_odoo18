from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare
from odoo.tools.misc import formatLang
from lxml import etree
import json
from collections import defaultdict
from datetime import date
from dateutil.relativedelta import relativedelta
import logging

from markupsafe import Markup

_logger = logging.getLogger(__name__)


def fy_period_split(fiscal_year, today):
    """Closed and open periods of a fiscal year on ``today``.

    Returns (current_idx, closed, open): current_idx is the fiscal-year month
    (1-12) of ``today`` (0 before the year starts, 13 after it ends); closed
    is every month up to and including the current one, open the rest.
    """
    if not fiscal_year or not fiscal_year.date_from:
        return 0, [], list(range(1, 13))
    start = fiscal_year.date_from
    if today < start:
        current = 0
    elif fiscal_year.date_to and today > fiscal_year.date_to:
        current = 13
    else:
        current = (today.year - start.year) * 12 + today.month - start.month + 1
        current = max(0, min(current, 13))
    closed = list(range(1, min(current, 12) + 1))
    return current, closed, [i for i in range(1, 13) if i not in closed]


class OtherCommitmentPlan(models.Model):
    _name = 'other.commitment'
    _description = 'Salary/Other Commitment Plan'
    _inherit = ['mail.thread']
    _order = 'name desc'

    name = fields.Char(string='Reference', readonly=True, copy=False, tracking=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', required=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, store=True, readonly=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', store=True, readonly=True)
    active = fields.Boolean(default=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled'),
    ], default='draft', tracking=True)

    tier = fields.Selection([('tier1', 'Tier 1'), ('tier2', 'Tier 2')], required=True, tracking=True)

    # ── Type: drives fetch-source, distribution method, and account
    # matching. 'salary' -> account.chapter.is_salary_allowance flag
    # (Group or Sub-Group level). 'other' -> account_group_id, matched
    # against account_id.chapter_group_id (parent-level chapters only).
    commitment_type = fields.Selection([
        ('salary', 'Salary & Allowance'),
        ('other', 'Other Expenditure'),
    ], string='Commitment Type', required=True, default='salary', tracking=True)

    account_group_id = fields.Many2one(
        'account.chapter',
        string='Account Group',
        domain="[('parent_id', '=', False), ('is_other_expenditure', '=', True)]",
        help="Required when Commitment Type is 'Other Expenditure'. Only "
             "top-level Groups can be selected here (chapters with no "
             "parent) - Sub-Groups (which have a parent_id set) are not "
             "valid values.",
    )

    segment1 = fields.Many2one('account.analytic.account', string='Segment 1', required=True)
    segment1_domain = fields.Char(compute='_compute_segment1_domain', store=False)

    line_ids = fields.One2many('other.commitment.line', 'plan_id')

    auto_created = fields.Boolean(
        string='Created by the System', readonly=True, copy=False,
        help="Created and approved automatically from the approved Budget "
             "Distribution. An Other Expenditure plan created this way holds "
             "every account flagged Other Expenditure (account, Sub Group or "
             "Group) and is always distributed equally, as Salary & Allowance.")

    source_distribution_id = fields.Many2one(
        'budget.distribution.t1', readonly=True, copy=False, tracking=True,
        help="The Budget Distribution (T1) this plan's lines were fetched from.",
    )

    quarter_groups_json = fields.Char(compute='_compute_quarter_groups_json', store=False)
    left_col_count = fields.Integer(compute='_compute_left_col_count', store=False)

    # Salary & Allowance is always Equal Distribution, Other Expenditure is
    # always Manual - client-confirmed, no longer admin-configurable via
    # ir.config_parameter.
    planning_method = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('trend', 'Trend Analysis'),
    ], string='Planning Method',
       compute='_compute_settings_methods',
       store=False)
    trend_years = fields.Integer(
        string='Trend Years', compute='_compute_settings_methods', store=False,
        help="Trend Analysis: previous fiscal years of actual expenditure used "
             "for the monthly pattern (organisation, otherwise Settings).")
    
    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True},
        # Only accounts flagged Other Expenditure themselves.
        domain="[('company_ids', 'in', [company_id]), "
               "('is_other_expenditure', '=', True)]",
        help="Other Expenditure: a specific account flagged Other "
             "Expenditure. With an Account Group chosen, only that Group's "
             "flagged accounts are listed and the plan takes this account "
             "only; without one, every flagged account is listed.",
    )
    account_domain = fields.Char(compute='_compute_account_domain', store=False)

    commitment_creation_method = fields.Selection([
        ('pull_from_distribution', 'Pull from Approved Budget Distribution'),
        ('manual_entry', 'Manual Entry'),
    ], string='Commitment Creation Method',
       compute='_compute_settings_methods',
       store=False,
       tracking=True,
       help="Pull from Approved Budget Distribution: System fetches budget data "
            "from the approved distribution for the selected account.\n"
            "Manual Entry: Allow users to fill in commitment details "
            "manually. Only accounts allowed for manual entry can be selected.",
    )

    @api.onchange('account_group_id')
    def _onchange_account_group_id(self):
        # Keep the Account only when it belongs to the chosen Group.
        if (self.account_group_id and self.account_id
                and self.account_id.sudo().with_context(show_parent_account=True)
                .chapter_group_id != self.account_group_id):
            self.account_id = False

    @api.depends('company_id', 'account_group_id')
    def _compute_account_domain(self):
        """Account: accounts flagged Other Expenditure themselves; with an
        Account Group chosen, only those of that Group."""
        for rec in self:
            domain = [('is_other_expenditure', '=', True)]
            company = rec.company_id or self.env.company
            domain.append(('company_ids', 'in', [company.id]))
            if rec.account_group_id:
                domain.append(('chapter_group_id', '=', rec.account_group_id.id))
            rec.account_domain = json.dumps(domain)


    @api.depends('commitment_type', 'segment1', 'auto_created')
    def _compute_settings_methods(self):
        ICPSudo = self.env['ir.config_parameter'].sudo()
        for rec in self:
            org = rec.segment1
            # System-created Other Expenditure plans work as Salary & Allowance.
            if rec.commitment_type == 'salary' or rec.auto_created:
                # Always Equal Distribution for every organisation; the
                # organisation / Settings value is not used.
                rec.planning_method = 'equal_distribution'
                rec.commitment_creation_method = 'pull_from_distribution'
                rec.trend_years = 0
            else:
                method = (org and org.planning_method_other_commitment) or ICPSudo.get_param('other_commitment.planning_method', 'manual')
                creation = (org and org.creation_method_other_commitment) or ICPSudo.get_param('other_commitment.creation_method', 'pull_from_distribution')
                rec.planning_method = method
                rec.commitment_creation_method = creation
                years = (org and org.trend_years_other_commitment) or int(
                    ICPSudo.get_param('other_commitment.trend_years', 3) or 3)
                rec.trend_years = max(years, 1)

    @api.depends('fiscal_year_id')
    def _compute_quarter_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            if not fy or not fy.date_from:
                rec.quarter_groups_json = '[]'
                continue
            start = fy.date_from
            groups = []
            for q in range(1, 5):
                m_start = (q - 1) * 3 + 1
                m_end = q * 3
                year_offset = (start.month - 1 + m_start - 1) // 12
                yr = start.year + year_offset
                end_year_offset = (start.month - 1 + m_end - 1) // 12
                end_yr = start.year + end_year_offset
                label = f"Q{q} {yr}" if yr == end_yr else f"Q{q} {yr}-{end_yr}"
                groups.append({
                    "label": label,
                    "columns": [f"month_{i:02d}" for i in range(m_start, m_end + 1)]
                               + [f"quarter_{q}_total"],
                })
            rec.quarter_groups_json = json.dumps(groups)

    @api.depends('company_id')
    def _compute_left_col_count(self):
        for rec in self:
            company_plans = rec.company_id.allowed_analytic_plan_ids
            mapped_plans = self.env['account.analytic.plan'].search([
                ('segments', 'in', [f'segment{i}' for i in range(1, 11)])
            ])
            visible_segments = len(company_plans & mapped_plans)
            rec.left_col_count = 3 + visible_segments

    @api.depends('tier')
    def _compute_segment1_domain(self):
        for rec in self:
            domain = [
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
            ]
            if rec.tier == 'tier1':
                domain.append(('tier_type_id.tier', '=', '1'))
            elif rec.tier == 'tier2':
                domain.append(('tier_type_id.tier', '=', '2'))
            rec.segment1_domain = json.dumps(domain)

    @api.constrains('fiscal_year_id')
    def _check_fiscal_year_open(self):
        """Only an open fiscal year can be chosen. Checked when the fiscal
        year is set or changed, so plans already saved are not affected when
        their year is closed later."""
        # Plans the Budget Distribution creates itself are made before the
        # year may be opened; only a user's choice is checked.
        if self.env.context.get('skip_fiscal_year_open_check'):
            return
        for rec in self:
            if rec.fiscal_year_id and rec.fiscal_year_id.state != 'open':
                raise ValidationError(_(
                    "Fiscal year %s is not open. "
                    "Choose an open fiscal year."
                ) % (rec.fiscal_year_id.display_name or ''))

    @api.constrains('commitment_type', 'commitment_creation_method', 'account_group_id', 'account_id', 'auto_created')
    def _check_account_group_or_account(self):
        for rec in self:
            if (rec.commitment_type == 'other' and rec.commitment_creation_method != 'manual_entry'
                    and not rec.auto_created):
                if not rec.account_group_id and not rec.account_id:
                    raise ValidationError(_(
                        "Please select either an Account Group or an Account "
                        "for an Other Expenditure Commitment Plan."
                    ))
                if rec.account_group_id and rec.account_id:
                    group = rec.account_id.sudo().with_context(
                        show_parent_account=True).chapter_group_id
                    if group != rec.account_group_id:
                        raise ValidationError(_(
                            "Account '%(account)s' does not belong to the "
                            "Account Group '%(group)s'."
                        ) % {'account': rec.account_id.display_name,
                             'group': rec.account_group_id.display_name})
            if rec.account_group_id and rec.account_group_id.parent_id:
                raise ValidationError(_(
                    "Account Group must be a top-level Group (no parent). "
                    "'%s' is a Sub-Group."
                ) % rec.account_group_id.display_name)

    @api.constrains('state')
    def _check_periods_on_submit(self):
        """On submission (T04 FIN.P04.05 to .07), checked on submit only so
        drafts can be saved while being filled:

        - Manual: every line needs an amount greater than zero in every month.
        - Trend Analysis: every month greater than zero (a month without
          history must be filled by hand), the months add up to the line's
          estimate, and the total stays within the Available Budget.
        """
        for rec in self:
            if rec.state != 'pending_approval' or rec.planning_method not in ('manual', 'trend'):
                continue
            if not rec.line_ids:
                raise ValidationError(_(
                    "Add at least one commitment line before submitting %(plan)s.",
                    plan=rec.name or _('the plan')))
            currency = rec.currency_id or rec.company_id.currency_id
            first = rec.line_ids[:1]
            labels = {i: first[f'month_label_{i:02d}'] for i in range(1, 13)}
            is_manual_entry = rec.commitment_creation_method == 'manual_entry'
            problems = []
            for line in rec.line_ids:
                account = line.account_id.display_name or _('(no account)')
                if (is_manual_entry
                        and float_compare(line.commitment_amount, 0.0,
                                          precision_rounding=currency.rounding) <= 0):
                    problems.append(_("%(account)s: Commitment Amount must be greater than zero.",
                                      account=account))
                missing = [
                    labels.get(i) or _('Month %(n)s', n=i)
                    for i in range(1, 13)
                    if float_compare(line[f'month_{i:02d}'], 0.0,
                                     precision_rounding=currency.rounding) <= 0
                ]
                if missing:
                    problems.append(_("%(account)s: enter an amount greater than zero for %(months)s.",
                                      account=account, months=', '.join(missing)))
                if rec.planning_method != 'trend':
                    continue
                estimate = line.commitment_amount if is_manual_entry else line.approved_budget
                total = line.total_months
                if float_compare(total, estimate, precision_rounding=currency.rounding) != 0:
                    problems.append(_(
                        "%(account)s: the months add up to %(total)s but must equal the "
                        "estimate of %(estimate)s.",
                        account=account, total=rec._fmt(total), estimate=rec._fmt(estimate)))
                budget = rec._available_budget(line)
                if float_compare(total, budget['available'], precision_rounding=currency.rounding) > 0:
                    problems.append(_(
                        "%(account)s: the commitment of %(total)s exceeds the available budget "
                        "of %(available)s (allocated %(allocated)s, existing commitments "
                        "%(committed)s, actual expenditure %(spent)s).",
                        account=account, total=rec._fmt(total),
                        available=rec._fmt(budget['available']),
                        allocated=rec._fmt(budget['allocated']),
                        committed=rec._fmt(budget['committed']),
                        spent=rec._fmt(budget['spent'])))
            if problems:
                if rec.planning_method == 'trend':
                    heading = _("Trend Analysis: the plan cannot be submitted yet. Please correct the following:")
                else:
                    heading = _("Manual estimation: every period needs a commitment amount "
                                "greater than zero before the plan can be submitted.")
                raise ValidationError("%s\n\n%s" % (heading, '\n'.join(problems)))

    @api.constrains('state')
    def _check_fully_distributed(self):
        """On submission (state -> Pending Approval, or Approved) every line
        must be fully distributed: its 12 months add up to its estimate
        (Approved Budget, or Commitment Amount for Manual Entry), so the
        Remaining balance is 0. Computed here from the months, not read from
        the stored budget_remaining, which can be stale."""
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            plan = rec.with_context(show_parent_account=True)
            if not plan.line_ids:
                raise ValidationError(_(
                    "Add at least one commitment line before submitting %(plan)s.",
                    plan=rec.name or _('the plan')))
            currency = rec.currency_id or rec.company_id.currency_id
            problems = []
            for line in plan.line_ids:
                estimate = plan._line_estimate(line)
                distributed = sum(line[f'month_{i:02d}'] for i in range(1, 13))
                remaining = estimate - distributed
                if not currency.is_zero(remaining):
                    problems.append(_(
                        "%(account)s: remaining %(remaining)s (estimate %(estimate)s, "
                        "distributed %(total)s).",
                        account=line.account_id.display_name or _('(no account)'),
                        remaining=rec._fmt(remaining),
                        estimate=rec._fmt(estimate),
                        total=rec._fmt(distributed)))
            if problems:
                raise ValidationError("%s\n\n%s" % (
                    _("%(plan)s cannot be submitted: the Remaining balance of every line must "
                      "be 0 (the whole amount distributed over the months). Use Distribute or "
                      "correct the monthly amounts.", plan=rec.name or _('The plan')),
                    '\n'.join(problems)))

    def _fmt(self, amount):
        currency = self.currency_id or self.company_id.currency_id
        return formatLang(self.env, amount, currency_obj=currency)

    def _segment_domain(self, line, field_map=None):
        """Analytic-line domain on the account and segments of ``line``."""
        field_map = field_map if field_map is not None else self._get_segment_field_map()
        domain = [('general_account_id', '=', line.account_id.id)]
        for i in range(1, 11):
            al_field = field_map.get(f'segment{i}')
            seg = line[f'segment{i}']
            if al_field and seg:
                domain.append((al_field, '=', seg.id))
        return domain

    def _available_budget(self, line):
        """Available Budget of a line in the plan's fiscal year (FIN.P04.03):
        allocated (the line's approved budget) - existing commitments -
        actual expenditures, read from the analytic lines of its account and
        segments. This plan's own encumbrances are not counted."""
        self.ensure_one()
        fy = self.fiscal_year_id
        AnalyticLine = self.env['account.analytic.line'].sudo()
        base = self._segment_domain(line) + [
            ('company_id', '=', self.company_id.id),
            ('date', '>=', fy.date_from),
            ('date', '<=', fy.date_to),
            ('general_account_id.system_defined', '=', False),
        ]
        committed_lines = AnalyticLine.search(base + [
            '|', ('is_commitment', '=', True), ('is_encumbrance', '=', True),
            ('salary_encumbrance_source_line_id', 'not in', self.line_ids.ids),
        ])
        actual_lines = AnalyticLine.search(base + [
            ('is_commitment', '=', False), ('is_encumbrance', '=', False),
        ])
        committed = abs(sum(committed_lines.mapped('amount')))
        spent = abs(sum(actual_lines.mapped('amount')))
        allocated = line.approved_budget
        return {
            'allocated': allocated,
            'committed': committed,
            'spent': spent,
            'available': allocated - committed - spent,
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                tier = vals.get('tier', 'tier1')
                ctype = vals.get('commitment_type', 'salary')
                seq_code = f'other.commitment.{ctype}.{tier}'
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or 'New'
        return super(OtherCommitmentPlan, self.with_context(show_parent_account=True)).create(vals_list)

    def unlink(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only plans in Draft status can be deleted."))
        return super().unlink()

    # ─────────────────────────────────────────────
    # Fetch from Budget
    # ─────────────────────────────────────────────
    def fetch_from_budget(self):
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before fetching budget data."))
        if not self.segment1:
            raise ValidationError(_("Please set a Segment 1 (Organization) before fetching budget data."))
        if (self.commitment_type == 'other' and not self.auto_created
                and not self.account_group_id and not self.account_id):
            raise ValidationError(_("Please select an Account Group or Account before fetching budget data."))

        # Budget distribution lines legitimately carry parent ("view") accounts,
        # so every read below must be able to see them.
        self = self.with_context(show_parent_account=True)

        distributions_t1 = self.env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
            ('x_active', '=', True),
        ])
        if not distributions_t1:
            raise ValidationError(_(
                "No approved Budget Distribution (T1) found for Fiscal Year '%(fy)s'."
            ) % {'fy': self.fiscal_year_id.name})

        if self.tier == 'tier1':
            distributions_t1 = distributions_t1.filtered(
                lambda d: d.segment1 and d.segment1.id == self.segment1.id
            )
        else:
            ancestor_segments = self.env['account.analytic.account'].search([
                ('id', 'parent_of', self.segment1.id),
            ])
            distributions_t1 = distributions_t1.filtered(
                lambda d: d.segment1 and d.segment1 in ancestor_segments
                          and d.segment1.id != self.segment1.id
            )

        if not distributions_t1:
            raise ValidationError(_(
                "No approved Budget Distribution (T1) found for Fiscal Year '%(fy)s' "
                "and Organisation '%(org)s'."
            ) % {'fy': self.fiscal_year_id.name, 'org': self.segment1.name})

        source_lines = distributions_t1.mapped('expenditure_line_ids')

        if self.tier == 'tier1':
            source_lines = source_lines.filtered(
                lambda l: l.segment1 and l.segment1.id == self.segment1.id
            )
        else:
            allowed_segments = self.env['account.analytic.account'].search([
                ('id', 'child_of', self.segment1.id),
            ])
            source_lines = source_lines.filtered(
                lambda l: l.segment1 and l.segment1 in allowed_segments
            )

        # ── Type-specific account filter ────────────────────────────────
        if self.commitment_type == 'other' and self.auto_created:
            # System-created plan: every account flagged Other Expenditure.
            source_lines = source_lines.filtered(
                lambda l: l.account_id and l.account_id.sudo().with_context(
                    show_parent_account=True)._is_other_expenditure_account()
            )
        elif self.commitment_type == 'other':
            if self.account_id:
                source_lines = source_lines.filtered(
                    lambda l: l.account_id and l.account_id.id == self.account_id.id
                )
            else:
                source_lines = source_lines.filtered(
                    lambda l: l.account_id and l.account_id.sudo().with_context(
                        show_parent_account=True
                    ).chapter_group_id.id == self.account_group_id.id
                )
        else:
            source_lines = source_lines.filtered(
                lambda l: l.account_id and l.account_id.sudo().with_context(
                    show_parent_account=True)._is_salary_allowance_account()
            )

        if not source_lines:
            if self.commitment_type == 'other' and self.auto_created:
                label = _('Other Expenditure')
            elif self.commitment_type == 'other':
                label = self.account_id.display_name if self.account_id else self.account_group_id.name
            else:
                label = _('Salary & Allowance')
            raise ValidationError(_(
                "No '%(label)s' expenditure lines found for Fiscal Year "
                "'%(fy)s' and Organisation '%(org)s'."
            ) % {'label': label, 'fy': self.fiscal_year_id.name, 'org': self.segment1.name})

        distributions_t1.ensure_one()
        self.source_distribution_id = distributions_t1.id

        def _line_key(rec):
            return (
                rec.account_id.id, rec.segment1.id, rec.segment2.id, rec.segment3.id,
                rec.segment4.id, rec.segment5.id, rec.segment6.id, rec.segment7.id,
                rec.segment8.id, rec.segment9.id, rec.segment10.id,
            )

        existing_map = {_line_key(l): l for l in self.line_ids}
        agg = defaultdict(float)
        meta = {}
        for dist_line in source_lines:
            key = _line_key(dist_line)
            agg[key] += dist_line.revised_distribution
            meta[key] = dist_line

        lines_to_create = []
        for key, total_approved in agg.items():
            dist_line = meta[key]
            existing_line = existing_map.get(key)
            if existing_line:
                existing_line.approved_budget = total_approved
            else:
                lines_to_create.append({
                    'plan_id': self.id,
                    'account_id': dist_line.account_id.id,
                    'segment1': dist_line.segment1.id,
                    'segment2': dist_line.segment2.id,
                    'segment3': dist_line.segment3.id,
                    'segment4': dist_line.segment4.id,
                    'segment5': dist_line.segment5.id,
                    'segment6': dist_line.segment6.id,
                    'segment7': dist_line.segment7.id,
                    'segment8': dist_line.segment8.id,
                    'segment9': dist_line.segment9.id,
                    'segment10': dist_line.segment10.id,
                    'approved_budget': total_approved,
                })
        if lines_to_create:
            self.env['other.commitment.line'].sudo().with_context(
                from_fetch_budget=True, show_parent_account=True).create(lines_to_create)

    # ─────────────────────────────────────────────
    # Distribution
    # ─────────────────────────────────────────────
    def distribute_data(self):
        self.ensure_one()
        # Salary plans the Budget Distribution creates itself are always
        # divided equally, whatever the organisation's planning method.
        if self.planning_method == 'manual' and not self.env.context.get('force_equal_distribution'):
            raise UserError(_("Distribution is not applicable for Manual planning method."))
        if not self.line_ids:
            raise UserError(_("No lines found."))
        if self.planning_method == 'trend' and not self.env.context.get('force_equal_distribution'):
            return self._distribute_trend()
        return self._distribute_equal()

    def _line_estimate(self, line):
        """The current-year estimate a line is distributed over."""
        if self.commitment_creation_method == 'manual_entry':
            return line.commitment_amount
        return line.approved_budget

    def _distribute_equal(self):
        currency = self.currency_id or self.company_id.currency_id
        precision = currency.decimal_places
        for line in self.line_ids:
            limit_amount = self._line_estimate(line)
            if not limit_amount:
                continue

            base_amount = round(limit_amount / 12, precision)
            vals = {f'month_{i:02d}': base_amount for i in range(1, 13)}
            distributed_total = base_amount * 12
            rounding_diff = round(limit_amount - distributed_total, precision)
            if rounding_diff:
                vals['month_12'] = round(vals['month_12'] + rounding_diff, precision)
            line.write(vals)

    # ─────────────────────────────────────────────
    # Trend Analysis (T04 FIN.P04.06)
    # ─────────────────────────────────────────────
    def _trend_history(self, lines, prior_years):
        """Historical actual expenditure (General Ledger, through the analytic
        lines) of each line's account and segments, per fiscal-year month.

        Returns {line id: {fy month (1-12): [amount of each prior year that
        had expenditure in that month]}}: a month's average only counts the
        years that spent in it."""
        self.ensure_one()
        AnalyticLine = self.env['account.analytic.line'].sudo()
        field_map = self._get_segment_field_map()
        history = {line.id: defaultdict(list) for line in lines}
        for line in lines:
            base = self._segment_domain(line, field_map) + [
                ('company_id', '=', self.company_id.id),
                ('is_commitment', '=', False),
                ('is_encumbrance', '=', False),
                ('general_account_id.system_defined', '=', False),
            ]
            for pfy in prior_years:
                groups = AnalyticLine._read_group(
                    base + [('date', '>=', pfy.date_from), ('date', '<=', pfy.date_to)],
                    ['date:month'], ['amount:sum'])
                start = pfy.date_from
                for month_start, amount in groups:
                    if not month_start or not amount:
                        continue
                    idx = (month_start.year - start.year) * 12 + month_start.month - start.month + 1
                    if 1 <= idx <= 12:
                        # Expenditure is negative on analytic lines.
                        history[line.id][idx].append(abs(amount))
        return history

    def _distribute_trend(self):
        """Apply the historical monthly pattern to each line's estimate:
        share = month average / total of the month averages, month =
        estimate x share. The months add up to the estimate exactly. Months
        (or whole lines) without history stay at 0 and are reported: the
        Finance Officer fills them before submitting."""
        self.ensure_one()
        fy = self.fiscal_year_id
        prior_years = self.env['account.fiscal.year'].search([
            ('company_id', '=', self.company_id.id),
            ('date_to', '<', fy.date_from),
        ], order='date_to desc', limit=self.trend_years or 3)
        if not prior_years:
            raise UserError(_(
                "Trend Analysis needs at least one previous Fiscal Year of actual "
                "expenditure before %(fy)s.", fy=fy.name))

        currency = self.currency_id or self.company_id.currency_id
        precision = currency.decimal_places
        lines = self.with_context(show_parent_account=True).line_ids
        history = self._trend_history(lines, prior_years)
        labels = {i: lines[:1][f'month_label_{i:02d}'] for i in range(1, 13)}

        no_history, gaps = [], []
        for line in lines:
            estimate = self._line_estimate(line)
            account = line.account_id.display_name or _('(no account)')
            averages = {idx: sum(vals) / len(vals)
                        for idx, vals in history[line.id].items() if vals}
            total_avg = sum(averages.values())
            if not estimate:
                continue
            if total_avg <= 0:
                line.write({f'month_{i:02d}': 0.0 for i in range(1, 13)})
                no_history.append(account)
                continue
            vals = {}
            for i in range(1, 13):
                share = averages.get(i, 0.0) / total_avg
                vals[f'month_{i:02d}'] = round(estimate * share, precision)
            diff = round(estimate - sum(vals.values()), precision)
            if diff:
                top = max(averages, key=averages.get)
                vals[f'month_{top:02d}'] = round(vals[f'month_{top:02d}'] + diff, precision)
            line.write(vals)
            empty = [labels.get(i) or str(i) for i in range(1, 13) if not averages.get(i)]
            if empty:
                gaps.append(_("%(account)s: %(months)s", account=account, months=', '.join(empty)))

        years_txt = ', '.join(prior_years.sorted('date_from').mapped('name'))
        body = Markup('<p>%s</p>') % _(
            "Trend Analysis applied using the actual expenditure of %(years)s.", years=years_txt)
        if no_history:
            body += Markup('<p>%s</p><ul>%s</ul>') % (
                _("No expenditure history: enter every month by hand before submitting."),
                Markup('').join(Markup('<li>%s</li>') % a for a in no_history))
        if gaps:
            body += Markup('<p>%s</p><ul>%s</ul>') % (
                _("Months without expenditure history (left at 0): enter them by hand "
                  "before submitting, keeping the total equal to the estimate."),
                Markup('').join(Markup('<li>%s</li>') % g for g in gaps))
        self.message_post(body=body)

    # ─────────────────────────────────────────────
    # Commitment creation on approval
    # ─────────────────────────────────────────────
    def _fy_index_to_date(self, fy_idx):
        self.ensure_one()
        fy = self.fiscal_year_id
        cal_month = ((fy.date_from.month - 1 + fy_idx - 1) % 12) + 1
        year_offset = (fy.date_from.month - 1 + fy_idx - 1) // 12
        return date(fy.date_from.year + year_offset, cal_month, 1)

    def _get_segment_field_map(self):
        AnalyticPlan = self.env['account.analytic.plan']
        AnalyticLine = self.env['account.analytic.line']
        field_map = {}
        for i in range(1, 11):
            plan = AnalyticPlan.search([('segments', '=', f'segment{i}')], limit=1)
            if not plan:
                continue
            al_field = plan._column_name() if hasattr(plan, '_column_name') else None
            if al_field and al_field in AnalyticLine._fields:
                field_map[f'segment{i}'] = al_field
        return field_map

    def _approve_system_generated(self, message):
        """Approve a plan the system created (salary plans from an approved
        Budget Distribution) without the tier review, which is meant for
        plans a user submits, and create its monthly encumbrances.
        Written directly: write() would ask for the tier validation."""
        for rec in self:
            rec._write({'state': 'approved'})
            rec.invalidate_recordset(['state'])
            rec._create_salary_encumbrances()
            rec.message_post(body=message)

    # Short type code used in the encumbrance reference.
    _ENCUMBRANCE_TYPE_CODES = {'salary': 'SAL', 'other': 'OTH'}

    def _encumbrance_ref(self, plan_line, fy_idx):
        """Reference of one monthly encumbrance:
        'CMT/<fiscal year>/<type>/<spending unit code>/<account code>/<month 01-12>',
        e.g. CMT/2027/SAL/1000000100200000/630000/01. <type> is SAL (Salary &
        Allowance) or OTH (Other Expenditure); the spending unit is the line's
        Segment 1; the month is the fiscal-year month (1 = first month)."""
        self.ensure_one()
        fy = self.fiscal_year_id
        year = fy.date_from.year if fy.date_from else (fy.name or '')
        ctype = self._ENCUMBRANCE_TYPE_CODES.get(
            self.commitment_type, (self.commitment_type or '').upper()[:3])
        unit = plan_line.segment1
        code = unit and (unit.code or str(unit.id))
        parts = ['CMT', str(year), ctype]
        if code:
            parts.append(code)
        account = plan_line.account_id.sudo().with_context(show_parent_account=True)
        if account.code:
            parts.append(account.code)
        parts.append('%02d' % fy_idx)
        return '/'.join(parts)

    def _create_salary_encumbrances(self):
        """Called on approval. One commitment analytic line per non-zero
        month, positive amount, dated the 1st of that calendar month, with
        the reference CMT/<year>/<type>/<spending unit>/<account>/<month> (see
        _encumbrance_ref)."""
        self.ensure_one()
        segment_field_map = self._get_segment_field_map()
        AnalyticLine = self.env['account.analytic.line']
        label = dict(self._fields['commitment_type'].selection).get(self.commitment_type)

        lines_to_create = []
        for plan_line in self.with_context(show_parent_account=True).line_ids:
            for fy_idx in range(1, 13):
                amount = getattr(plan_line, f'month_{fy_idx:02d}')
                if not amount:
                    continue
                existing = AnalyticLine.search([
                    ('salary_encumbrance_source_line_id', '=', plan_line.id),
                    ('salary_encumbrance_fy_index', '=', fy_idx),
                ], limit=1)
                if existing:
                    continue
                vals = {
                    'name': _('[%(plan)s] %(label)s Commitment - %(month)s') % {
                        'plan': self.name,
                        'label': label,
                        'month': self._fy_index_to_date(fy_idx).strftime('%B %Y'),
                    },
                    'ref': self._encumbrance_ref(plan_line, fy_idx),
                    'date': self._fy_index_to_date(fy_idx),
                    'company_id': self.company_id.id,
                    'general_account_id': plan_line.account_id.sudo().with_context(show_parent_account=True).id,
                    'amount': amount,
                    'is_encumbrance': True,
                    'salary_encumbrance_source_line_id': plan_line.id,
                    'salary_encumbrance_fy_index': fy_idx,
                }
                for i in range(1, 11):
                    al_field = segment_field_map.get(f'segment{i}')
                    seg_value = getattr(plan_line, f'segment{i}')
                    if al_field and seg_value:
                        vals[al_field] = seg_value.id
                lines_to_create.append(vals)

        if lines_to_create:
            AnalyticLine.create(lines_to_create)

    # ─────────────────────────────────────────────
    # Budget Distribution revision (mid-year update)
    # ─────────────────────────────────────────────
    def _period_split(self):
        """(current month, closed months, open months) of this plan's fiscal
        year today. A month is closed when it is up to and including the
        current month (see fy_period_split) OR, for a Salary & Allowance plan,
        when a posted salary bill exists for it (see _salary_bill_months)."""
        self.ensure_one()
        current, closed, open_ = fy_period_split(
            self.fiscal_year_id, fields.Date.context_today(self))
        billed = self._salary_bill_months()
        if billed - set(closed):
            closed = sorted(set(closed) | billed)
            open_ = [i for i in range(1, 13) if i not in closed]
        return current, closed, open_

    def _salary_bill_months(self):
        """Fiscal-year months (1-12) of this plan with a posted salary bill
        (Bill Type named like 'Salary', e.g. C07 Salary Bill) for the plan's
        organisation (Segment 1), by the bill's invoice date (accounting date
        when it has none). Empty for Other Expenditure plans."""
        self.ensure_one()
        fy = self.fiscal_year_id
        if self.commitment_type != 'salary' or not self.segment1 or not fy.date_from:
            return set()
        bill_types = self.env['bill.type'].sudo().search([('bill_type', 'ilike', 'payroll_bill')])
        if not bill_types:
            return set()
        start = fy.date_from
        end = fy.date_to or self._fy_index_to_date(12) + relativedelta(months=1, days=-1)
        bills = self.env['account.move'].sudo().search([
            ('state', '=', 'posted'),
            ('bill_type_id', 'in', bill_types.ids),
            ('segment1', '=', self.segment1.id),
            '|',
            '&', ('invoice_date', '>=', start), ('invoice_date', '<=', end),
            '&', '&', ('invoice_date', '=', False), ('date', '>=', start), ('date', '<=', end),
        ])
        months = set()
        for bill in bills:
            day = bill.invoice_date or bill.date
            idx = (day.year - start.year) * 12 + day.month - start.month + 1
            if 1 <= idx <= 12:
                months.add(idx)
        return months

    def _period_summary(self, current, closed, open_):
        """Text of the current / closed / open periods, for the chatter."""
        self.ensure_one()

        def label(idx):
            return self._fy_index_to_date(idx).strftime('%b %Y')

        if current == 0:
            current_txt = _('before the fiscal year')
        elif current == 13:
            current_txt = _('after the fiscal year')
        else:
            current_txt = _('%(month)s (month %(idx)s)') % {'month': label(current), 'idx': current}
        # Closed months can have gaps (a month closed by a posted salary bill).
        if not closed:
            closed_txt = '0'
        elif closed == list(range(closed[0], closed[-1] + 1)):
            closed_txt = '%s (%s - %s)' % (len(closed), label(closed[0]), label(closed[-1]))
        else:
            closed_txt = '%s (%s)' % (len(closed), ', '.join(label(i) for i in closed))
        return current_txt, closed_txt, len(open_)

    def _apply_distribution_revision(self, distribution, dropped=False):
        """Apply a revised (approved) Budget Distribution to this approved
        salary commitment: the closed periods (up to and including the current
        month) are kept with their encumbrances; the open periods are dropped
        and recreated from the new budget.

        Open month = (new budget - closed months) / open months; when the
        closed months already use more than the new budget, the open months
        take the new revision's monthly amount (new budget / 12).
        ``dropped``: the organisation is no longer in the distribution, so
        every line's budget becomes 0.
        """
        self.ensure_one()
        # salary_revision_update: the budget is changed before the months are
        # redone, and closed months may exceed a lowered budget.
        plan = self.with_context(show_parent_account=True, salary_revision_update=True)
        current, closed, open_ = plan._period_split()
        current_txt, closed_txt, open_count = plan._period_summary(current, closed, open_)
        _logger.info(
            "Salary commitment %s: revision %s - current period %s, closed periods %s, "
            "remaining open periods %s", plan.name, distribution.display_name,
            current_txt, closed_txt, open_count)

        intro = Markup(_(
            "<p>Budget Distribution revision <b>%(dist)s</b> applied.</p>"
            "<ul><li>Current period: %(current)s</li>"
            "<li>Closed periods kept: %(closed)s</li>"
            "<li>Remaining open periods: %(open)s</li></ul>")) % {
            'dist': distribution.display_name, 'current': current_txt,
            'closed': closed_txt, 'open': open_count}

        if not open_:
            plan.source_distribution_id = distribution.id
            plan.message_post(body=intro + Markup(_(
                "<p>No open period is left: nothing was changed.</p>")))
            return

        old_budget = {line.id: line.approved_budget for line in plan.line_ids}
        if dropped:
            plan.line_ids.write({'approved_budget': 0.0})
            plan.source_distribution_id = distribution.id
        else:
            plan.fetch_from_budget()
            new_lines = distribution.expenditure_line_ids.sudo()
            keys = {
                (l.account_id.id,) + tuple(l[f'segment{i}'].id for i in range(1, 11))
                for l in new_lines
            }
            for line in plan.line_ids:
                key = (line.account_id.id,) + tuple(line[f'segment{i}'].id for i in range(1, 11))
                if line.id in old_budget and key not in keys:
                    line.approved_budget = 0.0

        currency = plan.currency_id or plan.company_id.currency_id
        precision = currency.decimal_places
        rows = []
        for line in plan.line_ids:
            new_budget = line.approved_budget
            closed_sum = sum(line[f'month_{i:02d}'] for i in closed)
            remaining = new_budget - closed_sum
            shortfall = float_compare(remaining, 0.0, precision_rounding=currency.rounding) < 0
            if shortfall:
                monthly = round(new_budget / 12, precision)
                vals = {f'month_{i:02d}': monthly for i in open_}
            else:
                monthly = round(remaining / len(open_), precision)
                vals = {f'month_{i:02d}': monthly for i in open_}
                diff = round(remaining - monthly * len(open_), precision)
                if diff:
                    last = f'month_{open_[-1]:02d}'
                    vals[last] = round(vals[last] + diff, precision)
            line.write(vals)
            rows.append(Markup(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>") % (
                line.account_id.display_name or '',
                currency.format(old_budget.get(line.id, 0.0)),
                currency.format(new_budget),
                currency.format(monthly),
                _('Closed months already use more than the new budget: open months '
                  'take the new monthly amount.') if shortfall else ''))

        # Drop the open months' encumbrances and create them with the new amounts.
        self.env['account.analytic.line'].search([
            ('salary_encumbrance_source_line_id', 'in', plan.line_ids.ids),
            ('salary_encumbrance_fy_index', 'in', open_),
        ]).unlink()
        plan._create_salary_encumbrances()

        table = Markup(
            "<table class='table table-sm'><tr><th>%s</th><th>%s</th><th>%s</th>"
            "<th>%s</th><th>%s</th></tr>%s</table>") % (
            _('Account'), _('Old Budget'), _('New Budget'), _('Open Month Amount'),
            _('Note'), Markup('').join(rows))
        if dropped:
            intro += Markup(_("<p>The organisation is no longer in the distribution: "
                              "the open periods are set to 0.</p>"))
        plan.message_post(body=intro + table)

    def _delete_salary_encumbrances(self):
        AnalyticLine = self.env['account.analytic.line']
        for rec in self:
            AnalyticLine.search([
                ('salary_encumbrance_source_line_id', 'in', rec.line_ids.ids),
            ]).unlink()

    def write(self, vals):
        # Plan lines carry parent ("view") accounts: without this context the
        # approval (constraints, encumbrances) fails with an Access Error on
        # account.account.
        self = self.with_context(show_parent_account=True)
        res = super().write(vals)
        if vals.get('active') is False or vals.get('state') in ('cancelled', 'draft'):
            self._delete_salary_encumbrances()
        return res

    @api.model
    def get_views(self, views, options=None):
        # ... UNCHANGED from your current version, no edits needed ...
        res = super().get_views(views, options)
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
            try:
                arch = etree.fromstring(arch_str if isinstance(arch_str, bytes) else arch_str.encode('utf-8'))
            except Exception:
                continue
            for node in arch.xpath('//field'):
                field_name = node.get('name')
                if not field_name or not field_name.startswith('segment'):
                    continue
                if field_name == 'segment1_domain':
                    continue
                plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
                if not plan or plan not in company_allowed_plans:
                    node.set('column_invisible', '1')
                    node.set('invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue
                node.set('string', plan.name or field_name.capitalize())
                if field_name == 'segment1':
                    pass
                else:
                    allowed_field = f'allowed_{field_name}_ids'
                    allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                    allowed_ids = allowed_values.ids
                    if allowed_ids:
                        node.set('domain', f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
                    else:
                        node.set('domain', f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
        list_meta = res['views'].get('list')
        if list_meta and list_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(list_meta['arch'].encode('utf-8'))
                company = self.env.company
                for btn in tree_arch.xpath('//header/button'):
                    btn_name = btn.get('name')
                    if btn_name == 'action_payment_validate_tier' and company.mass_validate_label:
                        btn.set('string', company.mass_validate_label)
                    elif btn_name == 'action_payment_reject_tier' and company.mass_reject_label:
                        btn.set('string', company.mass_reject_label)
                list_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')
            except Exception:
                pass
        return res