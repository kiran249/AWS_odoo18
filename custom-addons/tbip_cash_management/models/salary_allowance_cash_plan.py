from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from collections import defaultdict
from lxml import etree
import json
from datetime import date

from markupsafe import Markup

from .other_commitment import fy_period_split


class SalaryAllowanceCashPlan(models.Model):
    _name = 'salary.allowance.cash.plan'
    _description = 'Salary & Allowance Cash Plan'
    _inherit = ['mail.thread', 'auth.document.mixin']
    _order = 'name desc'

    def _default_fiscal_year(self):
        """The company's fiscal year that contains today."""
        today = fields.Date.context_today(self)
        return self.env['account.fiscal.year'].search([
            ('company_id', '=', self.env.company.id),
            ('date_from', '<=', today),
            ('date_to', '>=', today),
        ], limit=1)

    name = fields.Char(string='Reference', readonly=True, copy=False, tracking=True)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', required=True, tracking=True,
        default=lambda self: self._default_fiscal_year())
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

    segment1 = fields.Many2one('account.analytic.account', string='Segment 1', required=True)
    segment1_domain = fields.Char(compute='_compute_segment1_domain', store=False)

    line_ids = fields.One2many('salary.allowance.cash.plan.line', 'plan_id')

    source_distribution_id = fields.Many2one('budget.distribution.t1', readonly=True, copy=False, tracking=True)

    # Mid-year updates: months up to and including the current one are closed.
    current_period_label = fields.Char(
        string='Current Period', compute='_compute_periods',
        help='Fiscal-year month of today.')
    closed_period_count = fields.Integer(
        string='Closed Periods', compute='_compute_periods',
        help='Months up to and including the current one: Fetch from Commitment '
             'no longer changes them.')
    open_period_count = fields.Integer(
        string='Remaining Open Periods', compute='_compute_periods',
        help='Months after the current one, still updated by Fetch from Commitment.')

    @api.depends('fiscal_year_id')
    def _compute_periods(self):
        today = fields.Date.context_today(self)
        for rec in self:
            current, closed, open_ = fy_period_split(rec.fiscal_year_id, today)
            rec.closed_period_count = len(closed)
            rec.open_period_count = len(open_)
            if 1 <= current <= 12:
                rec.current_period_label = '%s (%s)' % (
                    rec._fy_month_date(current).strftime('%b %Y'), current)
            elif current == 13:
                rec.current_period_label = _('After the fiscal year')
            else:
                rec.current_period_label = _('Before the fiscal year')

    def _fy_month_date(self, fy_idx):
        self.ensure_one()
        start = self.fiscal_year_id.date_from
        offset = start.month - 1 + fy_idx - 1
        return date(start.year + offset // 12, offset % 12 + 1, 1)

    quarter_groups_json = fields.Char(compute='_compute_quarter_groups_json', store=False)
    left_col_count = fields.Integer(compute='_compute_left_col_count', store=False)

    # ── same quarter-header / column-count computes as annual.cash.plan ──
    @api.depends('fiscal_year_id')
    def _compute_quarter_groups_json(self):
        import json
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
                    "columns": [f"month_{i:02d}" for i in range(m_start, m_end + 1)],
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
            rec.left_col_count = 3 + visible_segments  # sequence + account + approved_budget

    @api.depends('tier')
    def _compute_segment1_domain(self):
        import json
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

    @api.constrains('company_id', 'fiscal_year_id', 'segment1', 'tier', 'state')
    def _check_unique_plan_per_year_org(self):
        """One Salary & Allowance Cash Plan per organisation, tier and
        fiscal year. A cancelled plan does not count, so it can be replaced."""
        for rec in self:
            if rec.state == 'cancelled' or not (rec.fiscal_year_id and rec.segment1):
                continue
            duplicate = self.search([
                ('id', '!=', rec.id),
                ('company_id', '=', rec.company_id.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('segment1', '=', rec.segment1.id),
                ('tier', '=', rec.tier),
                ('state', '!=', 'cancelled'),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    "A Salary & Allowance Cash Plan for %(org)s and fiscal year "
                    "%(fy)s already exists: %(plan)s. Delete it (if in Draft) or "
                    "cancel it first to create a new one."
                ) % {'org': rec.segment1.display_name,
                     'fy': rec.fiscal_year_id.name,
                     'plan': duplicate.name})

    def _get_sequence_code(self):
        return f'salary.allowance.cash.plan.{self.tier}'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                tier = vals.get('tier', 'tier1')
                seq_code = f'salary.allowance.cash.plan.{tier}'
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or 'New'
        return super().create(vals_list)

    def unlink(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only plans in Draft status can be deleted."))
        return super().unlink()

    def fetch_from_budget(self):
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before fetching budget data."))
        if not self.segment1:
            raise ValidationError(_("Please set a Segment 1 (Organization) before fetching budget data."))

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
        else:  # tier2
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

        # ── Salary & Allowance filter — the whole point of this model ──
        source_lines = source_lines.filtered(
            lambda l: l.account_id and l.account_id.sudo().with_context(
                show_parent_account=True)._is_salary_allowance_account()
        )

        if not source_lines:
            raise ValidationError(_(
                "No Salary & Allowance expenditure lines found for Fiscal Year "
                "'%(fy)s' and Organisation '%(org)s'."
            ) % {'fy': self.fiscal_year_id.name, 'org': self.segment1.name})

        distributions_t1.ensure_one()
        self.source_distribution_id = distributions_t1.id

        def _line_key(rec):
            return (
                rec.account_id.id, rec.segment1.id, rec.segment2.id, rec.segment3.id,
                rec.segment4.id, rec.segment5.id, rec.segment6.id, rec.segment7.id,
                rec.segment8.id, rec.segment9.id, rec.segment10.id,
            )

        agg = defaultdict(float)
        meta = {}
        for dist_line in source_lines:
            key = _line_key(dist_line)
            agg[key] += dist_line.revised_distribution
            meta[key] = dist_line

        # Every fetch starts clean: existing lines (and their month amounts)
        # are removed and rebuilt from the budget. Done only after all the
        # checks above passed, so a failed fetch leaves the plan untouched.
        removed = len(self.line_ids)
        self.line_ids.sudo().unlink()

        lines_to_create = []
        for key, total_approved in agg.items():
            dist_line = meta[key]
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
        self.env['salary.allowance.cash.plan.line'].sudo().with_context(
            show_parent_account=True).create(lines_to_create)
        if removed:
            self.message_post(body=_(
                "Fetched from Budget: %(removed)s existing line(s) cleared, "
                "%(created)s line(s) created.") % {
                'removed': removed, 'created': len(lines_to_create)})

    # ─────────────────────────────────────────────
    # Fetch from Commitment — pulls Model 1's encumbrance actuals
    # ─────────────────────────────────────────────
    def fetch_from_salary_commitment(self):
        """Populate months from the encumbrances created by
        other.commitment, matched on
        (account, segment1..10). Like annual.cash.plan's
        fetch_from_commitments it reads is_encumbrance=True lines, but only
        those that carry salary_encumbrance_source_line_id - i.e. specifically the
        forecast/reserved amounts from Model 1, not actuals."""
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year."))
        if not self.line_ids:
            raise ValidationError(_("Please fetch budget first."))

        fy = self.fiscal_year_id
        fy_start_month = fy.date_from.month
        fy_start_year = fy.date_from.year

        def cal_to_fy_index(cal_month, cal_year):
            for idx in range(1, 13):
                cal_m = ((fy_start_month - 1 + idx - 1) % 12) + 1
                year_offset = (fy_start_month - 1 + idx - 1) // 12
                cal_y = fy_start_year + year_offset
                if cal_m == cal_month and cal_y == cal_year:
                    return idx
            return None

        analytic_lines = self.env['account.analytic.line'].search([
            ('is_encumbrance', '=', True),
            ('salary_encumbrance_source_line_id', '!=', False),
            ('salary_encumbrance_source_line_id.plan_id.commitment_type', '=', 'salary'),
            ('date', '>=', fy.date_from),
            ('date', '<=', fy.date_to),
            ('company_id', '=', self.company_id.id),
        ])

        segment_field_map = self.env['other.commitment']._get_segment_field_map() \
            if hasattr(self.env['other.commitment'], '_get_segment_field_map') \
            else self._get_segment_field_map()

        totals = defaultdict(lambda: defaultdict(float))
        for al in analytic_lines:
            if not al.date:
                continue
            fy_idx = cal_to_fy_index(al.date.month, al.date.year)
            if fy_idx is None:
                continue
            seg_values = tuple(
                (al[segment_field_map[f'segment{i}']].id
                 if f'segment{i}' in segment_field_map and al[segment_field_map[f'segment{i}']]
                 else False)
                for i in range(1, 11)
            )
            key = (al.general_account_id.id,) + seg_values
            totals[key][fy_idx] += al.amount

        line_keys = {
            line: (
                line.account_id.id,
                line.segment1.id if line.segment1 else False,
                line.segment2.id if line.segment2 else False,
                line.segment3.id if line.segment3 else False,
                line.segment4.id if line.segment4 else False,
                line.segment5.id if line.segment5 else False,
                line.segment6.id if line.segment6 else False,
                line.segment7.id if line.segment7 else False,
                line.segment8.id if line.segment8 else False,
                line.segment9.id if line.segment9 else False,
                line.segment10.id if line.segment10 else False,
            )
            for line in self.line_ids
        }
        # No salary commitment for any line of this plan: stop, change nothing.
        if not any(key in totals for key in line_keys.values()):
            raise UserError(_("Commitment Does Not Exist"))

        # Closed periods (up to and including the current month) keep their
        # amounts; only a line never filled yet gets them too.
        current, closed, open_ = fy_period_split(fy, fields.Date.context_today(self))
        kept = 0
        for line, key in line_keys.items():
            monthly_amounts = totals.get(key, {})
            months = list(range(1, 13))
            if closed and any(line[f'month_{idx:02d}'] for idx in closed):
                months = open_
                kept += 1
            month_vals = {f'month_{idx:02d}': monthly_amounts.get(idx, 0.0) for idx in months}
            if month_vals:
                line.write(month_vals)

        self.invalidate_recordset(['current_period_label', 'closed_period_count', 'open_period_count'])
        self.message_post(body=Markup(_(
            "<p>Fetched from Salary Commitment.</p><ul>"
            "<li>Current period: %(current)s</li>"
            "<li>Closed periods: %(closed)s (kept on %(kept)s line(s))</li>"
            "<li>Remaining open periods: %(open)s</li></ul>")) % {
            'current': self.current_period_label, 'closed': len(closed),
            'kept': kept, 'open': len(open_)})

    def _get_segment_field_map(self):
        # identical helper, duplicated here since this model has no
        # inheritance relationship to Model 1 - consider a shared mixin
        # if you want a single source of truth.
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
    
    @api.model
    def get_views(self, views, options=None):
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
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath('//field'):
                field_name = node.get('name')
                if not field_name or not field_name.startswith('segment'):
                    continue

                if field_name == 'segment1_domain':
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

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
                    allowed_field  = f'allowed_{field_name}_ids'
                    allowed_values = getattr(
                        user, allowed_field, self.env['account.analytic.account']
                    )
                    allowed_ids = allowed_values.ids
                    if allowed_ids:
                        node.set(
                            'domain',
                            f"[('id','child_of',{allowed_ids}),"
                            f"('block_entries','=',False)]",
                        )
                    else:
                        node.set(
                            'domain',
                            f"[('plan_id','=',{plan.id}),"
                            f"('block_entries','=',False)]",
                        )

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
