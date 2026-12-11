import json
import calendar
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare
from markupsafe import Markup
from lxml import etree
from datetime import date, datetime

# The first month of each fiscal-year quarter is planned by the Annual Cash
# Plan (its approval generates that month's plan), not by hand. Expenditure
# plans only; revenue and debt plans are not concerned.
FIRST_MONTH_OF_QUARTER_MSGS = {
    'expenditure': (
        "The selected month cannot be planned. A Monthly Cash Plan is "
        "prepared only for the 2nd and 3rd month of each quarter; the 1st "
        "month is planned in the quarterly Annual Cash Plan revision."),
}


class MonthlyCashPlan(models.Model):
    _name = 'monthly.cash.plan'
    _description = 'Monthly Cash Plan'
    _inherit = ['mail.thread', 'auth.document.mixin']
    _order = 'name desc'


    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        tracking=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )
    month_index = fields.Integer(
        string='Month (FY Position)',
        compute='_compute_month_display',
        store=True,
        tracking=True,
        help='1 = first month of the fiscal year, 2 = second, … 12 = last.',
    )
    month_selection = fields.Selection(
        selection='_get_month_selection',
        string='Month',
        required=True,
        tracking=True,
    )
    month_display = fields.Char(
        string='Month/Year',
        compute='_compute_month_display',
        store=True,
        help='Calendar month/year derived from fiscal year and month_selection.',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', tracking=True)

    active = fields.Boolean(default=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)


    plan_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Plan Type', required=True, tracking=True)

    value_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Type', tracking=True)

    version = fields.Char(
        string='Version',
        default='1.0',
        readonly=True,
        tracking=True,
    )


    allowed_account_ids = fields.Many2many(
        'account.account',
        compute='_compute_allowed_account_ids',
        string='Allowed Accounts',
        help='Accounts present in both the corresponding Annual Cash Plan lines '
             'and the relevant Budget Distribution (T1/T2): the only accounts an MCP line can use.',
    )
    source_annual_plan_id = fields.Many2one(
        'annual.cash.plan',
        string='Source Annual Plan',
        copy=False,
        index=True,
        tracking=True,
        help='The Annual Cash Plan this Monthly Cash Plan is derived from.',
    )
    source_annual_plan_version = fields.Char(
        string='Annual Plan Version',
        related='source_annual_plan_id.version',
        store=True,
        readonly=True,
    )
    source_annual_plan_base = fields.Char(
        string='Annual Plan Base Ref.',
        related='source_annual_plan_id.base_name',
        store=True,
        readonly=True,
    )


    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1', required=True
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )


    line_ids = fields.One2many(
        'monthly.cash.plan.line',
        'plan_id',
        string='Cash Plan Lines',
    )

    planning_method = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
        ('commitment', 'Commitment-Based'),
    ], string='Planning Method',
        compute='_compute_planning_method',
        store=False,
    )

    previous_year_percentage = fields.Float(
        string='Growth Rate',
        digits=(5, 2),
    )
    
    request_to_cancel = fields.Boolean(
        string='Request to Cancel',
        default=False,
    )


    is_debt_plan = fields.Boolean(
        string='Debt Plan',
        default=False,
        tracking=True,
    )

    @api.onchange('is_debt_plan')
    def _onchange_is_debt_plan(self):
        if self.is_debt_plan:
            today = fields.Date.context_today(self)
            fiscal_year = self.env['account.fiscal.year'].search([
                ('date_from', '<=', today),
                ('date_to', '>=', today),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
            if fiscal_year:
                self.fiscal_year_id = fiscal_year

            debt_segment = self.env['account.analytic.account'].search([
                ('is_debt', '=', True),
                ('plan_id.segments', '=', 'segment1'),
            ], limit=1)
            if debt_segment:
                self.segment1 = debt_segment

            # Auto-load source annual plan once FY and segment are set
            plan_type = self.plan_type or self.env.context.get('default_plan_type')
            if self.fiscal_year_id and self.segment1 and plan_type:
                plan = self.env['annual.cash.plan'].search([
                    ('fiscal_year_id', '=', self.fiscal_year_id.id),
                    ('segment1',       '=', self.segment1.id),
                    ('plan_type',      '=', plan_type),
                    ('is_debt_plan',   '=', True),
                    ('company_id',     '=', self.env.company.id),
                    ('state',          '=', 'approved'),
                    ('active',         '=', True),
                ], order='version desc', limit=1)
                self.source_annual_plan_id = plan or False
        else:
            self.fiscal_year_id = False
            self.segment1 = False
            self.source_annual_plan_id = False
    
    @api.constrains('tier', 'plan_type', 'is_debt_plan')
    def _check_tier_required(self):
        for rec in self:
            if not rec.is_debt_plan and not rec.tier:
                raise ValidationError(_("Tier is required for Revenue and Expenditure plans."))
        
    
    # @api.model
    # def _get_month_selection(self):
    #     """
    #     Returns only the 3 calendar months of the current quarter so the
    #     dropdown stays clean for NEW records, but always includes whatever
    #     month is already stored on an existing record being viewed/edited —
    #     otherwise opening a record from a past quarter throws an invalid
    #     selection error.
    #     """
    #     today = fields.Date.context_today(self)

    #     fy_id = self.env.context.get('default_fiscal_year_id')
    #     if fy_id:
    #         fy = self.env['account.fiscal.year'].browse(fy_id)
    #         valid_months = set(self._get_current_quarter_cal_months(fy))
    #     else:
    #         q_start = ((today.month - 1) // 3) * 3 + 1
    #         valid_months = {q_start, q_start + 1, q_start + 2}

    #     # Case 1: self is bound to real, already-saved record(s) — covers
    #     # opening a form directly, reload, breadcrumb navigation, etc.
    #     for rec in self:
    #         if isinstance(rec.id, int) and rec.month_selection:
    #             valid_months.add(int(rec.month_selection))

    #     # Case 2: fallback via active_id — covers cases where self is empty
    #     # but the client still passed active_id in context.
    #     active_id = self.env.context.get('active_id')
    #     if active_id:
    #         try:
    #             record = self.env['monthly.cash.plan'].browse(active_id)
    #             if record.exists() and record.month_selection:
    #                 valid_months.add(int(record.month_selection))
    #         except Exception:
    #             pass

    #     return [
    #         (str(m), calendar.month_name[m])
    #         for m in sorted(valid_months)
    #     ]

    @api.model
    def _get_month_selection(self):
        """
        Always returns all 12 calendar months. This must never filter by
        quarter/context — Odoo evaluates a dynamic Selection's options against
        an empty recordset (never bound to the record being viewed), so any
        value excluded here will crash the client the moment an existing
        record stores that value. The "only current quarter is pickable"
        restriction is enforced by _onchange_validate_month_selection below,
        which runs against the real in-progress record.
        """
        return [(str(m), calendar.month_name[m]) for m in range(1, 13)]


    def _get_current_quarter_cal_months(self, fy=None):
        """
        Returns the 3 calendar month numbers that belong to the current
        quarter of the given (or self's) fiscal year.
        """
        fy = fy or self.fiscal_year_id
        if not fy or not fy.date_from:
            return list(range(1, 13))

        today = fields.Date.context_today(self)
        fy_start_month = fy.date_from.month
        current_fy_index = ((today.month - fy_start_month) % 12) + 1
        current_quarter = (current_fy_index - 1) // 3
        q_fy_indices = [
            current_quarter * 3 + 1,
            current_quarter * 3 + 2,
            current_quarter * 3 + 3,
        ]
        return [
            ((fy_start_month - 1 + idx - 1) % 12) + 1
            for idx in q_fy_indices
        ]

    @api.depends(
        'source_annual_plan_id',
        'source_annual_plan_id.source_distribution_id',
        'source_annual_plan_id.line_ids.account_id',
    )
    def _compute_allowed_account_ids(self):
        for rec in self:
            annual = rec.source_annual_plan_id
            if not annual:
                rec.allowed_account_ids = [(6, 0, [])]
                continue
            dist_ids = annual._budget_distribution_account_ids() or set()
            acp_ids = set(annual.line_ids.with_context(show_parent_account=True).mapped('account_id').ids)
            allowed = dist_ids.intersection(acp_ids)
            rec.allowed_account_ids = [(6, 0, list(allowed))]

    def _fy_month_index(self, cal_month=None):
        """Position (1-12) in the fiscal year of the plan's month."""
        self.ensure_one()
        fy = self.fiscal_year_id
        cal_month = cal_month or (self.month_selection and int(self.month_selection))
        if not fy or not fy.date_from or not cal_month:
            return 0
        return ((int(cal_month) - fy.date_from.month) % 12) + 1

    def _quarter_first_month_applies(self):
        """The first month of a quarter can't be planned by hand on this plan:
        expenditure plans only (not revenue, not debt). The system's own
        generation (Annual Cash Plan, default plans) passes
        bypass_quarter_check."""
        self.ensure_one()
        return (not self.is_debt_plan
                and self.plan_type in FIRST_MONTH_OF_QUARTER_MSGS
                and not self.env.context.get('bypass_quarter_check'))

    def _is_quarter_first_month_blocked(self):
        self.ensure_one()
        index = self._fy_month_index()
        return bool(index) and index % 3 == 1 and self._quarter_first_month_applies()

    def _first_month_of_quarter_msg(self):
        return _(FIRST_MONTH_OF_QUARTER_MSGS.get(
            self.plan_type, FIRST_MONTH_OF_QUARTER_MSGS['expenditure']))

    def _next_unapproved_quarter_first_month(self):
        """Calendar month of the next month to plan when it is the first month
        of a quarter (so it can't be planned by hand), else False."""
        self.ensure_one()
        fy = self.fiscal_year_id
        if not fy or not fy.date_from or not self._quarter_first_month_applies():
            return False
        domain = [
            ('fiscal_year_id', '=', fy.id),
            ('plan_type', '=', self.plan_type),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
            ('is_debt_plan', '=', False),
            ('tier', '=', self.tier),
        ]
        if self.segment1:
            domain.append(('segment1', '=', self.segment1.id))
        approved = {
            self._fy_month_index(int(m))
            for m in self.env['monthly.cash.plan'].search(domain).mapped('month_selection') if m
        }
        next_index = next((i for i in range(1, 13) if i not in approved), None)
        if not next_index or next_index % 3 != 1:
            return False
        return ((fy.date_from.month - 1 + next_index - 1) % 12) + 1

    def _get_allowed_cal_months(self, fy=None):
        """
        The month that can be planned next: the one after the last approved
        month of the fiscal year, or its first month when none is approved.

        Example (Jan-Dec year, Jul and Aug approved) -> September.

        While the fiscal year is running, planning stops at the end of the
        current quarter. A year that has not started can be planned ahead,
        and a year that has ended can still be finished.
        """

        fy = fy or self.fiscal_year_id
        if not fy or not fy.date_from:
            return list(range(1, 13))

        fy_start_month = fy.date_from.month

        domain = [
            ('fiscal_year_id', '=', fy.id),
            ('plan_type', '=', self.plan_type),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
        ]
        if self.segment1:
            domain.append(('segment1', '=', self.segment1.id))
        if self.is_debt_plan:
            domain.append(('is_debt_plan', '=', True))
        else:
            domain.extend([
                ('is_debt_plan', '=', False),
                ('tier', '=', self.tier),
            ])
        approved = self.env['monthly.cash.plan'].search(domain)
        approved_indices = {
            ((int(m) - fy_start_month) % 12) + 1
            for m in approved.mapped('month_selection') if m
        }

        next_index = next((i for i in range(1, 13) if i not in approved_indices), None)
        if next_index is None:
            return []

        # The first month of a quarter comes from the Annual Cash Plan: until
        # it is approved, no month can be planned by hand.
        if next_index % 3 == 1 and self._quarter_first_month_applies():
            return []

        today = fields.Date.context_today(self)
        if fy.date_from <= today <= (fy.date_to or today):
            today_index = ((today.month - fy_start_month) % 12) + 1
            quarter_end = ((today_index - 1) // 3 + 1) * 3
            if next_index > quarter_end:
                return []

        return [((fy_start_month - 1 + next_index - 1) % 12) + 1]

    # ─────────────────────────────────────────────
    # Computes
    # ─────────────────────────────────────────────
    @api.depends('fiscal_year_id', 'month_selection')
    def _compute_month_display(self):
        for rec in self:
            fy = rec.fiscal_year_id
            if fy and fy.date_from and rec.month_selection:
                cal_month = int(rec.month_selection)
                fy_start_month = fy.date_from.month
                cal_year = (fy.date_from.year
                            if cal_month >= fy_start_month
                            else fy.date_from.year + 1)
                rec.month_display = (
                    f"{calendar.month_name[cal_month]} {cal_year}"
                )
                rec.month_index = ((cal_month - fy_start_month) % 12) + 1
            else:
                rec.month_display = ''
                rec.month_index = 0

    def _month_bounds(self):
        """First and last date of this Monthly Cash Plan's calendar month."""
        self.ensure_one()
        fy = self.fiscal_year_id
        if not fy or not fy.date_from or not self.month_selection:
            return None, None
        cal_month = int(self.month_selection)
        fy_start_month = fy.date_from.month
        cal_year = (fy.date_from.year if cal_month >= fy_start_month
                    else fy.date_from.year + 1)
        first = date(cal_year, cal_month, 1)
        last = date(cal_year, cal_month, calendar.monthrange(cal_year, cal_month)[1])
        return first, last

    @api.depends('plan_type', 'tier')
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

    @api.depends()
    def _compute_planning_method(self):
        method = self.env['ir.config_parameter'].sudo().get_param(
            'annual_cash_plan.planning_method', 'manual'
        )
        for rec in self:
            rec.planning_method = method

    # ─────────────────────────────────────────────
    # Onchanges
    # ─────────────────────────────────────────────
    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_clear_month(self):
        """Clear month selection when FY changes — valid months may differ."""
        self.month_selection = False

    @api.onchange('month_selection', 'fiscal_year_id')
    def _onchange_validate_month_selection(self):
        """
        Immediately warn and clear the selection if the chosen month
        falls outside the allowed months for the current position in quarter.
        """
        if not self.month_selection or not self.fiscal_year_id:
            return
        if self._is_quarter_first_month_blocked():
            self.month_selection = False
            return {
                'warning': {
                    'title': _('Validation Error'),
                    'message': self._first_month_of_quarter_msg(),
                }
            }
        allowed_months = self._get_allowed_cal_months()
        cal_month = int(self.month_selection)
        if cal_month not in allowed_months:
            month_names = [calendar.month_name[m] for m in allowed_months]
            self.month_selection = False
            next_month = self._next_unapproved_quarter_first_month()
            if not month_names and next_month:
                message = _(
                    "Monthly Cash Plan is prepared for the 2nd and 3rd month of "
                    "every quarter. %s is the first month of the quarter: it is "
                    "planned as part of the quarterly Annual Cash Plan revision "
                    "and must be approved before the next month can be planned."
                ) % calendar.month_name[next_month]
            elif not month_names:
                message = _(
                    "No month can be planned right now: every month up to the "
                    "end of the current quarter already has an approved plan."
                )
            else:
                message = _(
                    "Only the following months can be planned right now:\n\n"
                    "%s."
                ) % ', '.join(month_names)
            return {
                'warning': {
                    'title': _('Validation Error'),
                    'message': message,
                }
            }

    @api.onchange('fiscal_year_id', 'segment1', 'plan_type', 'tier', 'is_debt_plan')
    def _onchange_auto_source_annual_plan(self):
        self.source_annual_plan_id = False

        is_debt = self.is_debt_plan or self.env.context.get('default_is_debt_plan', False)
        plan_type = self.plan_type or self.env.context.get('default_plan_type')

        if is_debt:
            # For debt: FY is auto-set, segment is auto-set — search as soon as both exist
            if not (self.fiscal_year_id and self.segment1 and plan_type):
                return
            plan = self.env['annual.cash.plan'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('segment1',       '=', self.segment1.id),
                ('plan_type',      '=', plan_type),
                ('is_debt_plan',   '=', True),
                ('company_id',     '=', self.env.company.id),
                ('state',          '=', 'approved'),
                ('active',         '=', True),
            ], order='version desc', limit=1)
            self.source_annual_plan_id = plan or False

        else:
            # Normal logic — need FY, segment1, plan_type and tier
            tier = self.tier or self.env.context.get('default_tier')
            if not (self.fiscal_year_id and self.segment1 and plan_type and tier):
                return
            plan = self.env['annual.cash.plan'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('segment1',       '=', self.segment1.id),
                ('plan_type',      '=', plan_type),
                ('is_debt_plan',   '=', False),
                ('tier',           '=', tier),
                ('company_id',     '=', self.env.company.id),
                ('state',          '=', 'approved'),
                ('active',         '=', True),
            ], order='version desc', limit=1)
            self.source_annual_plan_id = plan or False

        self._compute_allowed_account_ids()

    # ─────────────────────────────────────────────
    # Constraints
    # ─────────────────────────────────────────────
    @api.constrains(
        'fiscal_year_id', 'month_selection',
        'segment1', 'plan_type', 'tier', 'company_id', 'is_debt_plan',
    )
    def _check_monthly_plan_rules(self):
        for rec in self:
            if not rec.fiscal_year_id or not rec.month_selection or not rec.segment1:
                continue

            fy = rec.fiscal_year_id
            fy_start_month = fy.date_from.month if fy.date_from else 1
            cal_month = int(rec.month_selection)

            # Build annual plan lookup domain
            annual_domain = [
                ('fiscal_year_id', '=', fy.id),
                ('segment1',       '=', rec.segment1.id),
                ('plan_type',      '=', rec.plan_type),
                ('is_debt_plan',   '=', rec.is_debt_plan),
                ('company_id',     '=', rec.company_id.id),
                ('state',          '=', 'approved'),
                ('active',         '=', True),
            ]
            if not rec.is_debt_plan:
                annual_domain.append(('tier', '=', rec.tier))

            annual_plan = self.env['annual.cash.plan'].search(annual_domain, limit=1)

            if not annual_plan:
                raise ValidationError(_(
                    "No approved Annual Cash Plan found for:\n"
                    "  Organisation : %s\n"
                    "  Fiscal Year  : %s\n"
                    "  Plan Type    : %s\n"
                    "%s\n\n"
                    "Please ensure an approved Annual Cash Plan exists "
                    "before creating a Monthly Cash Plan."
                ) % (
                    rec.segment1.name,
                    fy.name,
                    dict(rec._fields['plan_type'].selection).get(rec.plan_type, rec.plan_type),
                    '' if rec.is_debt_plan else '  Tier         : %s\n' % dict(
                        rec._fields['tier'].selection).get(rec.tier, rec.tier),
                ))

            if not rec.source_annual_plan_id:
                rec.source_annual_plan_id = annual_plan

            source_dist = annual_plan.source_distribution_id
            if source_dist:
                active_field = 'active' if 'active' in source_dist._fields else 'x_active'
                if not source_dist[active_field]:
                    raise ValidationError(_(
                        "The Budget Distribution used to populate Annual Cash Plan "
                        "'%(plan)s' has since been revised.\n\n"
                        "Please create a new revision of the Annual Cash Plan and "
                        "re-fetch budget data before creating further Monthly Cash "
                        "Plans for '%(org)s'."
                    ) % {
                        'plan': annual_plan.name,
                        'org':  rec.segment1.name,
                    })
            
            # Skip quarter-ordering checks for debt plans
            if rec.is_debt_plan:
                # Just check for duplicates
                duplicate = self.search_count([
                    ('fiscal_year_id',  '=', fy.id),
                    ('month_selection', '=', rec.month_selection),
                    ('segment1',        '=', rec.segment1.id),
                    ('plan_type',       '=', rec.plan_type),
                    ('is_debt_plan',    '=', True),
                    ('company_id',      '=', rec.company_id.id),
                    ('state',           '!=', 'cancelled'),
                    ('id',              '!=', rec.id),
                ])
                if duplicate:
                    raise ValidationError(_(
                        "A Monthly Cash Plan already exists for %s, %s (%s)."
                    ) % (rec.month_display, rec.segment1.name, rec.plan_type))
                continue

            # Non-debt: the first month of a quarter comes from the Annual
            # Cash Plan, not by hand (bypassed by the system's generation).
            if rec._is_quarter_first_month_blocked():
                raise ValidationError(rec._first_month_of_quarter_msg())

            # Non-debt: existing quarter-ordering + duplicate logic unchanged
            current_fy_index = ((cal_month - fy_start_month) % 12) + 1
            current_quarter  = (current_fy_index - 1) // 3
            q_fy_indices     = [
                current_quarter * 3 + 1,
                current_quarter * 3 + 2,
                current_quarter * 3 + 3,
            ]
            prior_fy_indices = [idx for idx in q_fy_indices if idx < current_fy_index]

            for prior_idx in prior_fy_indices:
                prior_cal_month = ((fy_start_month - 1 + prior_idx - 1) % 12) + 1
                prior_exists = self.search_count([
                    ('fiscal_year_id',  '=', fy.id),
                    ('month_selection', '=', str(prior_cal_month)),
                    ('segment1',        '=', rec.segment1.id),
                    ('plan_type',       '=', rec.plan_type),
                    ('tier',            '=', rec.tier),
                    ('company_id',      '=', rec.company_id.id),
                    ('state',           '=', 'approved'),
                    ('id',              '!=', rec.id),
                ])
                if not prior_exists:
                    raise ValidationError(_(
                        "Cannot create a Monthly Cash Plan for %s — "
                        "%s must exist and be in 'Approved' state first."
                    ) % (calendar.month_name[cal_month], calendar.month_name[prior_cal_month]))

            duplicate = self.search_count([
                ('fiscal_year_id',  '=', fy.id),
                ('month_selection', '=', rec.month_selection),
                ('segment1',        '=', rec.segment1.id),
                ('plan_type',       '=', rec.plan_type),
                ('tier',            '=', rec.tier),
                ('company_id',      '=', rec.company_id.id),
                ('state',           '!=', 'cancelled'),
                ('id',              '!=', rec.id),
            ])
            if duplicate:
                raise ValidationError(_(
                    "A Monthly Cash Plan already exists for %s, %s (%s)."
                ) % (rec.month_display, rec.segment1.name, rec.plan_type))

    
    def _get_sequence_code(self):
        plan_type = self.plan_type or self.env.context.get('default_plan_type', 'expenditure')
        is_debt = self.is_debt_plan or self.env.context.get('default_is_debt_plan', False)
        if is_debt:
            return f'monthly.cash.plan.debt.{plan_type}'
        tier = self.tier or self.env.context.get('default_tier', 'tier1')
        tier_suffix = 't1' if tier == 'tier1' else 't2'
        return f'monthly.cash.plan.{plan_type}.{tier_suffix}'
    
    # ─────────────────────────────────────────────
    # ORM Overrides
    # ─────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['name'] = 'New'
        records = super().create(vals_list)
        for record in records:
            # The record's own Plan Type / Tier / Debt flag pick the sequence
            # (MCP, MRF, MPDCP, ...); context defaults only as a fallback.
            record.name = (
                self.env['ir.sequence'].next_by_code(record._get_sequence_code())
                or 'New'
            )
        return records

    def unlink(self):
        if any(rec.state == 'approved' for rec in self):
            raise ValidationError(_(
                "Approved Monthly Cash Plans cannot be deleted. "
                "Please cancel them first."
            ))
        return super().unlink()

    # ─────────────────────────────────────────────
    # get_views: dynamic segment label / domain
    # ─────────────────────────────────────────────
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

                analytic_plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not analytic_plan or analytic_plan not in company_allowed_plans:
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

                node.set('string', analytic_plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    pass 
                else:
                    allowed_field = f'allowed_{field_name}_ids'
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
                            f"[('plan_id','=',{analytic_plan.id}),"
                            f"('block_entries','=',False)]",
                        )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res

    # ─────────────────────────────────────────────
    # Actions
    # ─────────────────────────────────────────────
    def action_view_source_annual_plan(self):
        self.ensure_one()
        if not self.source_annual_plan_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': _('Source Annual Cash Plan'),
            'res_model': 'annual.cash.plan',
            'view_mode': 'form',
            'res_id': self.source_annual_plan_id.id,
            'target': 'current',
        }

    def action_open_comparison(self):
        self.ensure_one()
        return {
            'name': 'Monthly Cash Plan Preparation - Comparison View',
            'type': 'ir.actions.act_window',
            'res_model': 'mcp.comparison.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_plan_id': self.id,
                'default_fiscal_year_id': self.fiscal_year_id.id,
                'default_segment1': self.segment1.id,
                'show_parent_account': True,
            }
        }

    def _build_lines_from_annual_plan(self, annual_plan, month_index):
        month_field = f'month_{month_index:02d}'

        line_vals = []
        for aline in annual_plan.line_ids:
            line_vals.append((0, 0, {
                'account_id':      aline.account_id.id,
                'segment1':        aline.segment1.id   if aline.segment1  else False,
                'segment2':        aline.segment2.id   if aline.segment2  else False,
                'segment3':        aline.segment3.id   if aline.segment3  else False,
                'segment4':        aline.segment4.id   if aline.segment4  else False,
                'segment5':        aline.segment5.id   if aline.segment5  else False,
                'segment6':        aline.segment6.id   if aline.segment6  else False,
                'segment7':        aline.segment7.id   if aline.segment7  else False,
                'segment8':        aline.segment8.id   if aline.segment8  else False,
                'segment9':        aline.segment9.id   if aline.segment9  else False,
                'segment10':       aline.segment10.id  if aline.segment10 else False,
                'approved_budget': aline.approved_budget,
                'planned_amount':  getattr(aline, month_field, 0.0),
                'budget_ceiling_type_id': aline.budget_ceiling_type_id.id,
                'sequence':        aline.sequence,
            }))
        return line_vals
    
    # ─────────────────────────────────────────────
    # Generation helper (called by annual.cash.plan)
    # ─────────────────────────────────────────────
    @api.model
    def _generate_from_annual_plan(self, annual_plan, month_index):
        """
        Create a new Monthly Cash Plan for the given FY-relative month_index
        from an approved Annual Cash Plan.
        Caller is responsible for cancelling any existing plan first.
        """
        annual_plan.ensure_one()

        fy = annual_plan.fiscal_year_id
        if not fy or not fy.date_from:
            raise UserError(_(
                "Cannot generate a Monthly Cash Plan: "
                "the Annual Cash Plan has no valid Fiscal Year with a start date."
            ))

        fy_start_month = fy.date_from.month
        cal_month = ((fy_start_month - 1 + month_index - 1) % 12) + 1

        monthly_plan = self.with_context(bypass_quarter_check=True).create({
            'fiscal_year_id':           fy.id,
            'month_selection':          str(cal_month),
            'month_index':              month_index,
            'plan_type':                annual_plan.plan_type,
            'tier':                     annual_plan.tier or False,
            'is_debt_plan':             annual_plan.is_debt_plan,
            'segment1':                 annual_plan.segment1.id,
            'company_id':               annual_plan.company_id.id,
            'source_annual_plan_id':    annual_plan.id,
            'version':                  annual_plan.version,
            'value_type':               annual_plan.value_type,
            'previous_year_percentage': annual_plan.previous_year_percentage,
        })
        # Lines are added once the plan exists: fitting them to the quarter
        # needs the plan's organisation, tier and sibling Monthly Cash Plans.
        line_vals = self._build_lines_from_annual_plan(annual_plan, month_index)
        adjusted = monthly_plan._fit_line_vals_to_quarter(line_vals, month_index)
        monthly_plan.write({'line_ids': line_vals})
        monthly_plan._post_quarter_adjustments(adjusted, month_index)
        monthly_plan.with_context(force_quarter_recompute=True)._compute_quarter_balance()
        if self.env.context.get('approve_generated_mcp'):
            monthly_plan._approve_system_generated(_(
                "Approved by the system: generated from the approved Annual "
                "Cash Plan %s."
            ) % annual_plan.display_name)
        # The figures above can be replaced later in the transaction (an
        # approved plan then keeps 0): store them again as its last step.
        monthly_plan._store_quarter_figures_at_commit()
        return monthly_plan

    def _approve_system_generated(self, message):
        """Approve a Monthly Cash Plan the system generated, without the
        tier review (meant for plans a user submits). Written directly, as
        write() would ask for the tier validation. Every review of the plan
        is removed: the system approval replaces it, so the plan shows no
        approval banner and no reviewer keeps it as a to-do. The tier
        validation module adds the Approval History line."""
        for plan in self:
            plan._freeze_actual_collection()
            plan._freeze_budget_executed()
            plan._freeze_commitments()
            if 'review_ids' in plan._fields:
                plan.sudo().review_ids.unlink()
            plan._write({'state': 'approved'})
            plan.invalidate_recordset()
            plan.message_post(body=message)

    def _compute_quarter_balance(self):
        """Recompute quarter figures for all lines belonging to this monthly cash plan."""
        for plan in self:
            plan.line_ids.with_context(force_quarter_recompute=True)._compute_quarter_balance()

    _QUARTER_FIELDS = ('quarter_cash_plan_total', 'quarter_utilized_amount',
                       'quarter_cash_plan_balance')

    def _quarter_line_values(self):
        """{line id: (quarter total, utilised)} for the lines of these plans."""
        result = {}
        for plan in self:
            m_idx = plan.month_index or plan._fy_month_index()
            for line in plan.line_ids:
                key = (
                    line.account_id.id,
                    line.segment1.id or plan.segment1.id or False,
                    line.segment2.id or False, line.segment3.id or False,
                    line.segment4.id or False, line.segment5.id or False,
                    line.segment6.id or False, line.segment7.id or False,
                    line.segment8.id or False, line.segment9.id or False,
                    line.segment10.id or False,
                )
                result[line.id] = plan._quarter_figures(key, month_index=m_idx)
        return result

    def _store_quarter_figures(self):
        """Work out and store the quarter figures of the lines of these plans,
        whatever their state. Written in SQL after a full flush, so no pending
        recomputation or cached value of the transaction can replace them."""
        plans = self.exists()
        if not plans:
            return
        self.env.flush_all()
        values = plans._quarter_line_values()
        for line_id, (total, utilized) in values.items():
            self.env.cr.execute("""
                UPDATE monthly_cash_plan_line
                   SET quarter_cash_plan_total = %s,
                       quarter_utilized_amount = %s,
                       quarter_cash_plan_balance = %s
                 WHERE id = %s
            """, (total, utilized, total - utilized, line_id))
        Line = self.env['monthly.cash.plan.line']
        lines = Line.browse(list(values))
        lines.invalidate_recordset(list(self._QUARTER_FIELDS), flush=False)
        for fname in self._QUARTER_FIELDS:
            self.env.remove_to_compute(Line._fields[fname], lines)

    def _store_quarter_figures_at_commit(self):
        """Store the quarter figures of these plans as the last step of the
        transaction (after the approval and consolidation that follow the
        generation), so the stored figures are the final ones."""
        if not self:
            return
        cr = self.env.cr
        pending = cr.precommit.data.setdefault('monthly_cash_plan.quarter_figures', set())
        if not pending:
            env = self.env

            def _store():
                ids = cr.precommit.data.pop('monthly_cash_plan.quarter_figures', set())
                env['monthly.cash.plan'].sudo().browse(ids)._store_quarter_figures()

            cr.precommit.add(_store)
        pending.update(self.ids)

    def action_populate_lines_from_annual_plan(self):
        """
        Populate (or re-populate) lines on this draft Monthly Cash Plan
        from the linked Annual Cash Plan for the selected month.
        """
        self.ensure_one()

        if not self.source_annual_plan_id:
            raise UserError(_(
                "No Source Annual Plan is linked.\n\n"
                "Please select a Fiscal Year, Organization, and Plan Type first."
            ))
        if not self.month_selection:
            raise UserError(_("Please select a Month before populating lines."))
        if self.state != 'draft':
            raise UserError(_("Lines can only be populated in Draft state."))
        if not self.source_annual_plan_id.line_ids:
            raise UserError(_(
                "The linked Annual Cash Plan '%s' has no lines."
            ) % self.source_annual_plan_id.name)

        fy_start_month = self.fiscal_year_id.date_from.month
        month_index = ((int(self.month_selection) - fy_start_month) % 12) + 1

        line_vals = self._build_lines_from_annual_plan(
            self.source_annual_plan_id, month_index
        )

        adjusted = self._fit_line_vals_to_quarter(line_vals, month_index)

        self.line_ids.unlink()
        self.write({'line_ids': line_vals})
        self._post_quarter_adjustments(adjusted, month_index)

    def _quarter_utilization_tracked(self):
        """Whether _quarter_figures counts the other Monthly Cash Plans of the
        quarter. It does not for debt plans or a plan missing its fiscal
        year / organisation / tier: the balance is then the whole quarter."""
        self.ensure_one()
        return not self.is_debt_plan and bool(
            self.fiscal_year_id and self.segment1 and self.tier)

    def _fit_line_vals_to_quarter(self, line_vals, month_index):
        """Fit the Planned Amount of new lines to what is left in the quarter.

        Balance of a line = Annual Cash Plan total of the quarter minus what
        the other Monthly Cash Plans of the quarter plan on it (never below 0).

        * Last month of the quarter: Planned Amount = balance, so the three
          months add up to the quarter total (revenue and expenditure alike).
        * Other months: Planned Amount is capped at the balance.

        line_vals: (0, 0, vals) commands, changed in place.
        Returns [(account_id, annual_plan_amount, new_amount)] for each line
        whose amount changed.
        """
        self.ensure_one()
        currency = self.currency_id or self.company_id.currency_id
        is_last_month = month_index % 3 == 0 and self._quarter_utilization_tracked()
        adjusted = []
        for _cmd, _id, vals in line_vals:
            line_key = (
                vals.get('account_id') or False,
                vals.get('segment1') or False, vals.get('segment2') or False,
                vals.get('segment3') or False, vals.get('segment4') or False,
                vals.get('segment5') or False, vals.get('segment6') or False,
                vals.get('segment7') or False, vals.get('segment8') or False,
                vals.get('segment9') or False, vals.get('segment10') or False,
            )
            total, utilized = self._quarter_figures(line_key, month_index)
            balance = currency.round(max(total - utilized, 0.0))
            vals['quarter_cash_plan_total'] = total
            vals['quarter_utilized_amount'] = utilized
            vals['quarter_cash_plan_balance'] = total - utilized
            planned = vals.get('planned_amount') or 0.0
            cmp = float_compare(planned, balance, precision_rounding=currency.rounding)
            if cmp > 0 or (is_last_month and cmp < 0):
                vals['planned_amount'] = balance
                adjusted.append((vals.get('account_id'), planned, balance))
        return adjusted

    def _post_quarter_adjustments(self, adjusted, month_index):
        """Log on the chatter the lines _fit_line_vals_to_quarter changed."""
        self.ensure_one()
        if not adjusted:
            return
        currency = self.currency_id or self.company_id.currency_id
        accounts = self.env['account.account'].with_context(
            show_parent_account=True).browse([r[0] for r in adjusted if r[0]])
        names = {a.id: a.display_name for a in accounts}
        items = Markup('').join(
            Markup('<li>%s: %s → %s</li>') % (
                names.get(acc_id, ''), currency.format(acp), currency.format(new))
            for acc_id, acp, new in adjusted)
        if month_index % 3 == 0 and self._quarter_utilization_tracked():
            intro = _(
                "Fetched from %(acp)s. This is the last month of the quarter, so "
                "the Planned Amount was set to what is left of the quarter "
                "(quarter total minus the earlier months) on %(count)s line(s) "
                "(Annual Cash Plan → Planned):")
        else:
            intro = _(
                "Fetched from %(acp)s. Earlier months of the quarter already "
                "use part of it, so the Planned Amount was reduced to what is "
                "left in the quarter on %(count)s line(s) (Annual Cash Plan → "
                "Planned):")
        self.message_post(body=Markup('%s<ul>%s</ul>') % (
            intro % {'acp': self.source_annual_plan_id.name, 'count': len(adjusted)},
            items))

    def _quarter_figures(self, line_key, month_index=None):
        """(quarter total, utilised) of one line of this plan.

        line_key = (account, segment1 .. segment10) ids. Total: the Annual
        Cash Plan months of the quarter for that line. Utilised: what the
        other Monthly Cash Plans of the quarter plan on it (0 for debt).
        """
        self.ensure_one()
        plan = self
        annual = plan.source_annual_plan_id
        month_index = month_index or plan.month_index or plan._fy_month_index()
        if not annual or not month_index:
            return 0.0, 0.0

        quarter = (month_index - 1) // 3
        fy_indices = [quarter * 3 + 1, quarter * 3 + 2, quarter * 3 + 3]

        def _key(l):
            seg1_id = l.segment1.id if l.segment1 else (l.plan_id.segment1.id if l.plan_id and l.plan_id.segment1 else False)
            return (
                l.account_id.id,
                seg1_id,
                l.segment2.id if l.segment2 else False,
                l.segment3.id if l.segment3 else False,
                l.segment4.id if l.segment4 else False,
                l.segment5.id if l.segment5 else False,
                l.segment6.id if l.segment6 else False,
                l.segment7.id if l.segment7 else False,
                l.segment8.id if l.segment8 else False,
                l.segment9.id if l.segment9 else False,
                l.segment10.id if l.segment10 else False,
            )

        matching_annual_lines = annual.line_ids.filtered(lambda l: _key(l) == line_key)
        if not matching_annual_lines and line_key[0]:
            matching_annual_lines = annual.line_ids.filtered(
                lambda l: l.account_id.id == line_key[0] and
                          (l.segment1.id if l.segment1 else (l.plan_id.segment1.id if l.plan_id and l.plan_id.segment1 else False)) == line_key[1]
            )
        if not matching_annual_lines and line_key[0]:
            matching_annual_lines = annual.line_ids.filtered(lambda l: l.account_id.id == line_key[0])

        total = sum(
            sum(getattr(al, f'month_{idx:02d}') for idx in fy_indices)
            for al in matching_annual_lines
        )

        if plan.is_debt_plan or not (plan.fiscal_year_id and plan.segment1 and plan.tier):
            return total, 0.0

        quarter_months = plan._get_quarter_cal_months()
        sibling_mcps = self.env['monthly.cash.plan'].search([
            ('fiscal_year_id', '=', plan.fiscal_year_id.id),
            ('segment1', '=', plan.segment1.id),
            ('tier', '=', plan.tier),
            ('plan_type', '=', plan.plan_type),
            ('is_debt_plan', '=', plan.is_debt_plan),
            ('company_id', '=', plan.company_id.id),
            ('state', '!=', 'cancelled'),
            ('month_selection', 'in', [str(m) for m in quarter_months]),
            ('id', '!=', plan._origin.id if plan._origin else plan.id),
        ])
        utilized = sum(sibling_mcps.mapped('line_ids').filtered(
            lambda l: _key(l) == line_key).mapped('planned_amount'))
        return total, utilized

    # monthly.cash.plan — helper for calendar months of the CLRP-side lookup
    def _get_quarter_cal_months(self):
        """Calendar months belonging to the FY quarter of self.month_selection."""
        self.ensure_one()
        fy = self.fiscal_year_id
        if not fy or not fy.date_from or not self.month_selection:
            return []
        fy_start_month = fy.date_from.month
        cal_month = int(self.month_selection)
        fy_idx = ((cal_month - fy_start_month) % 12) + 1
        quarter = (fy_idx - 1) // 3
        q_fy_indices = [quarter * 3 + 1, quarter * 3 + 2, quarter * 3 + 3]
        return [((fy_start_month - 1 + idx - 1) % 12) + 1 for idx in q_fy_indices]
    
    def action_cancel(self):
        for rec in self:
            rec.state = 'cancelled'

    def _freeze_actual_collection(self):
        """Keep each line's Actual Collection as it is now: an approved plan
        no longer follows receipts recorded or cleared after its approval."""
        lines = self.filtered(lambda p: p.plan_type == 'revenue').line_ids
        if not lines:
            return
        live = lines._live_actual_collection()
        for line in lines:
            line.actual_collection_approved = live.get(line.id, 0.0)

    def _freeze_budget_executed(self):
        """Keep each line's Budget Executed as it is now: an approved plan
        no longer follows spending posted after its approval."""
        lines = self.line_ids
        if not lines:
            return
        live = lines._live_budget_executed()
        for line in lines:
            line.budget_executed_approved = live.get(line.id, 0.0)

    def _freeze_commitments(self):
        """Keep each line's Commitment Amount and Executed Commitments as
        they are now: an approved plan no longer follows commitments raised
        or released after its approval."""
        lines = self.line_ids
        if not lines:
            return
        live = lines._live_commitment_amounts()
        for line in lines:
            raised, released = live.get(line.id, (0.0, 0.0))
            line.write({
                'commitment_amount_approved': raised,
                'executed_commitment_amount_approved': released,
            })

    def write(self, vals):
        if vals.get('state') == 'approved':
            to_approve = self.filtered(lambda p: p.state != 'approved')
            to_approve._freeze_actual_collection()
            to_approve._freeze_budget_executed()
            to_approve._freeze_commitments()
        return super().write(vals)


class MonthlyCashPlanLine(models.Model):
    _name = 'monthly.cash.plan.line'
    _description = 'Monthly Cash Plan Line'
    _order = 'sequence, id'


    plan_id = fields.Many2one(
        'monthly.cash.plan',
        string='Monthly Cash Plan',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='plan_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        related='plan_id.fiscal_year_id',
        store=True,
        readonly=True,
    )
    month_display = fields.Char(
        related='plan_id.month_display',
        string='Month',
        store=False,
        readonly=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)


    account_id = fields.Many2one(
        'account.account',
        string='Account',
        domain="[('company_ids', 'in', [company_id])]",
        context={'show_parent_account': True},
    )

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string='Revenue Type',
        readonly=True,
        help='Revenue type (budget ceiling type) of the Annual Cash Plan line '
             'this line was populated from.',
    )

    account_chapter_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_account_chapter_id',
        store=True,
        readonly=True,
        help='Sub Group of the account, read under sudo so parent/restricted '
             'accounts fetched from the budget do not raise an access error.',
    )

    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_account_chapter_id(self):
        # Read under sudo with show_parent_account, as annual.cash.plan.line
        # does: plan accounts may be parent / restricted ones.
        for line in self:
            line.account_chapter_id = line.account_id.sudo().with_context(
                show_parent_account=True).account_chapter_id


    segment1  = fields.Many2one('account.analytic.account', default=lambda self: self._default_segment1(), string='Segment 1')
    segment2  = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3  = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4  = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5  = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6  = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7  = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8  = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9  = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')


    approved_budget = fields.Monetary(
        string='Annual Approved Budget',
        help='Approved budget from the source Annual Cash Plan line.',
    )
    planned_amount = fields.Monetary(
        string='Planned Amount',
        help='The amount planned for this specific month.',
    )
    remaining_amount = fields.Monetary(
        string="Remaining Amount",
        compute='_compute_remaining_amount',
        help="Planned Amount minus all posted Vendor Bill lines matched to "
            "this Account/Organisation for this plan's month.",
    )
    budget_executed = fields.Monetary(
        string='Budget Executed',
        compute='_compute_budget_executed',
        help='Budget executed as of today: the Practical amount of the budget '
             'lines this line falls under, matched as the budget check matches '
             'a transaction (account on the company control level, and '
             'segments 1 to 10). A view account at Account control level '
             'counts the posting accounts beneath it. Once the plan is '
             'approved, it keeps the figure of its approval.',
    )
    budget_executed_approved = fields.Monetary(
        string='Budget Executed at Approval',
        readonly=True,
        copy=False,
    )
    actual_collection = fields.Monetary(
        string='Actual Collection to Date',
        compute='_compute_actual_collection',
        help="Approved revenue receipts (cheques only once cleared) dated from "
             "the start of the fiscal year up to the end of this plan's month "
             "(cumulative), matching this line's account and segments "
             "1 to 10. A view account counts the posting accounts beneath it. "
             "Kept as it was when the plan was approved.",
    )
    # Actual Collection at the moment the plan was approved: an approved plan
    # shows this figure instead of the live one.
    actual_collection_approved = fields.Monetary(
        string='Actual Collection at Approval',
        readonly=True,
        copy=False,
    )
    remaining_collection = fields.Monetary(
        string='Remaining Collection',
        compute='_compute_remaining_collection',
        help="Annual Revenue minus Actual Collection to Date: what is still to "
             "be collected this fiscal year. Revenue plans only.",
    )

    @api.depends('approved_budget', 'actual_collection', 'plan_id.plan_type')
    def _compute_remaining_collection(self):
        for line in self:
            line.remaining_collection = (
                line.approved_budget - line.actual_collection
                if line.plan_id.plan_type == 'revenue' else 0.0)

    @api.depends('account_id', 'segment1', 'segment2', 'segment3', 'segment4',
                 'segment5', 'segment6', 'segment7', 'segment8', 'segment9',
                 'segment10', 'plan_id.plan_type', 'plan_id.fiscal_year_id',
                 'plan_id.month_selection', 'plan_id.company_id', 'currency_id',
                 'plan_id.state', 'actual_collection_approved')
    def _compute_actual_collection(self):
        approved = self.filtered(lambda l: l.plan_id.state == 'approved')
        for line in approved:
            line.actual_collection = line.actual_collection_approved
        live = (self - approved)._live_actual_collection()
        for line in self - approved:
            line.actual_collection = live.get(line.id, 0.0)

    def _live_actual_collection(self):
        """{line id: amount} of the matching receipts as of now."""
        result = {}
        Receipt = self.env['revenue.receipt'].sudo()
        AnnualPlan = self.env['annual.cash.plan']
        seg_names = [f'segment{i}' for i in range(1, 11)]

        lines = self.filtered(lambda l: l.account_id and l.plan_id.plan_type == 'revenue')
        for plan in lines.plan_id:
            month_start, date_to = plan._month_bounds()
            if not month_start:
                continue
            # Cumulative: from the start of the fiscal year up to the end of
            # the plan's month (a February plan counts January and February).
            date_from = plan.fiscal_year_id.date_from
            plan_lines = lines.filtered(lambda l: l.plan_id == plan)

            # Posting accounts of each line (a view account counts its children).
            posting = {
                line.id: AnnualPlan._get_posting_account_ids(
                    line.account_id.sudo().with_context(show_parent_account=True))
                for line in plan_lines
            }
            all_accounts = set().union(*posting.values())
            if not all_accounts:
                continue

            receipts = Receipt.search([
                ('state', '=', 'approved'),
                ('date', '>=', date_from),
                ('date', '<=', date_to),
                ('revenue_account_id', 'in', list(all_accounts)),
                ('journal_id.company_id', '=', plan.company_id.id),
            ]).filtered(
                # A cheque is only collected once it has cleared.
                lambda r: r.payment_category != 'cheque' or r.cheque_status == 'cleared'
            )
            if not receipts:
                continue

            # Group once: (account, segment1..10) -> receipts.
            by_key = {}
            for r in receipts:
                key = (r.revenue_account_id.id,) + tuple(r[s].id or False for s in seg_names)
                by_key.setdefault(key, []).append(r)

            company = plan.company_id or self.env.company
            for line in plan_lines:
                currency = line.currency_id or company.currency_id
                segs = tuple(line[s].id or False for s in seg_names)
                total = 0.0
                for acc_id in posting[line.id]:
                    for r in by_key.get((acc_id,) + segs, []):
                        total += r.currency_id._convert(
                            r.amount, currency, company, r.date)
                result[line.id] = total
        return result

    @api.depends('account_id', 'segment1', 'segment2', 'segment3', 'segment4',
                 'segment5', 'segment6', 'segment7', 'segment8', 'segment9',
                 'segment10', 'plan_id.fiscal_year_id', 'plan_id.company_id',
                 'plan_id.state', 'budget_executed_approved')
    def _compute_budget_executed(self):
        approved = self.filtered(lambda l: l.plan_id.state == 'approved')
        for line in approved:
            line.budget_executed = line.budget_executed_approved
        live = (self - approved)._live_budget_executed()
        for line in self - approved:
            line.budget_executed = live.get(line.id, 0.0)

    def _live_budget_executed(self):
        """{line id: Budget Executed as of today}."""
        result = {}
        BudgetLine = self.env['budget.lines'].sudo()
        today = fields.Date.context_today(self)
        for line in self:
            plan = line.plan_id
            fy = plan.fiscal_year_id
            account = line.account_id.sudo().with_context(show_parent_account=True)
            if not (account and fy and fy.date_from and fy.date_to):
                result[line.id] = 0.0
                continue
            # As of today, inside the plan's fiscal year.
            as_of = min(max(today, fy.date_from), fy.date_to)
            domain = [('date_from', '<=', as_of), ('date_to', '>=', as_of)]

            # Same matching as account.move._check_budget_for_entry_move.
            control_level = (plan.company_id or self.env.company).control_level
            if control_level == 'group':
                if not account.chapter_group_id:
                    result[line.id] = 0.0
                    continue
                domain.append(('account_chapter_id', '=', account.chapter_group_id.id))
            elif control_level == 'sub_group':
                if not account.account_chapter_id:
                    result[line.id] = 0.0
                    continue
                domain.append(('account_sub_chapter_id', '=', account.account_chapter_id.id))
            elif account.account_type == 'view':
                # A view account is only a heading: nothing posts to it, so it
                # executes through the posting accounts beneath it.
                posting_ids = self.env['annual.cash.plan']._get_posting_account_ids(account)
                if not posting_ids:
                    result[line.id] = 0.0
                    continue
                domain.append(('account_id', 'in', list(posting_ids)))
            else:
                domain.append(('account_id', '=', account.id))
            for i in range(1, 11):
                domain.append((f'segment{i}', '=', line[f'segment{i}'].id or False))

            result[line.id] = sum(BudgetLine.search(domain).mapped('practical_amount'))
        return result

    # monthly.cash.plan.line

    quarter_cash_plan_total = fields.Monetary(
        string='Quarter Cash Plan Total',
        compute='_compute_quarter_balance',
        store=True,
        help='Sum of this line\'s Annual Cash Plan amounts for all months in '
            'the current fiscal-year quarter. Sourced from the Annual Cash '
            'Plan rather than sibling Monthly Cash Plans, since MCPs for '
            'later months in the quarter may not exist yet.',
    )
    quarter_utilized_amount = fields.Monetary(
        string='Quarter Utilized Amount',
        compute='_compute_quarter_balance',
        store=True,
        help='Sum of Weekly Utilized Amount across all approved Cash Limit '
            'Release Plans within this fiscal-year quarter, for this '
            'Organisation / Tier / Plan Type.',
    )
    quarter_cash_plan_balance = fields.Monetary(
        string='Quarter Cash Plan Balance',
        compute='_compute_quarter_balance',
        store=True,
        help='Quarter Cash Plan Total minus Quarter Utilized Amount.',
    )

    # Commitment figures are read live from the commitment (encumbrance)
    # analytic lines while the plan is Draft or Pending Approval, so a
    # commitment raised or released after the lines were fetched shows
    # straight away. On approval they are kept (the *_approved fields), as
    # Budget Executed and Actual Collection are. Debt Cash Plans only; zero
    # otherwise.
    commitment_amount = fields.Monetary(
        string='Commitment Amount',
        compute='_compute_commitment_execution_amounts',
        help="Commitments raised: the positive commitment (encumbrance) "
             "analytic lines matching this line's Account and Segments 1 to "
             "10, dated in the plan's calendar month. Debt Cash Plans only. "
             "Kept as it was when the plan was approved.",
    )
    executed_commitment_amount = fields.Monetary(
        string='Executed / Fulfilled Commitment',
        compute='_compute_commitment_execution_amounts',
        help="Commitments released: the negative commitment (encumbrance) "
             "analytic lines of the same Account, Segments and month, created "
             "when a bill is posted or a commitment is reduced or cancelled. "
             "Kept as it was when the plan was approved.",
    )
    outstanding_commitment_amount = fields.Monetary(
        string='Outstanding / Pending Commitment',
        compute='_compute_commitment_execution_amounts',
        help='Commitment Amount minus Executed Commitments (never below zero).',
    )
    commitment_amount_approved = fields.Monetary(
        string='Commitment Amount at Approval',
        readonly=True,
        copy=False,
    )
    executed_commitment_amount_approved = fields.Monetary(
        string='Executed Commitments at Approval',
        readonly=True,
        copy=False,
    )
    prev_year_actual = fields.Monetary(
        string='Previous Year Actuals',
        compute='_compute_prev_year_actual',
        help='Actual execution amount from the corresponding calendar month '
             'of the previous fiscal year, providing a historical baseline '
             'for cash planning.',
    )
    uncommitted_po_balance = fields.Monetary(
        string='Below Threshold Balance',
        compute='_compute_uncommitted_po_balance',
        help='Uncommitted Purchase Orders (Pending Approval) for this Account '
             'and Segments during the plan\'s month.',
    )

    @api.depends(
        'account_id',
        'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
        'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
        'plan_id.fiscal_year_id', 'plan_id.month_selection',
        'plan_id.is_debt_plan', 'company_id', 'plan_id.state',
        'commitment_amount_approved', 'executed_commitment_amount_approved',
    )
    def _compute_commitment_execution_amounts(self):
        """Commitment Amount (raised), Executed (released) and Outstanding
        = max(Commitment - Executed, 0). An approved plan shows the figures
        kept at its approval; any other plan the live ones."""
        approved = self.filtered(lambda l: l.plan_id.state == 'approved')
        live = (self - approved)._live_commitment_amounts()
        for rec in self:
            if rec in approved:
                raised = rec.commitment_amount_approved
                released = rec.executed_commitment_amount_approved
            else:
                raised, released = live.get(rec.id, (0.0, 0.0))
            rec.commitment_amount = raised
            rec.executed_commitment_amount = released
            rec.outstanding_commitment_amount = max(raised - released, 0.0)

    def _live_commitment_amounts(self):
        """{line id: (raised, released)} as of now, from the commitment
        (encumbrance) analytic lines of the same company, Account and
        Segments 1 to 10 dated in the plan's calendar month: raised = sum of
        the positive lines, released = |sum of the negative lines| (bills,
        reductions and cancellations). Debt Cash Plans only."""
        result = {}
        lines = self.filtered(lambda l: l.plan_id.is_debt_plan and l.account_id and l.company_id)
        if not lines:
            return result
        AnalyticLine = self.env['account.analytic.line'].sudo()
        segment_field_map = self.env['annual.cash.plan']._get_segment_field_map()
        segments = [(f'segment{i}', segment_field_map[f'segment{i}'])
                    for i in range(1, 11) if segment_field_map.get(f'segment{i}')]

        for plan in lines.plan_id:
            first, last = plan._month_bounds()
            if not first:
                continue
            plan_lines = lines.filtered(lambda l: l.plan_id == plan)
            by_key = {}
            for al in AnalyticLine.search([
                ('is_encumbrance', '=', True),
                ('company_id', 'in', plan_lines.company_id.ids),
                ('general_account_id', 'in', plan_lines.account_id.ids),
                ('date', '>=', first),
                ('date', '<=', last),
            ]):
                key = (al.company_id.id, al.general_account_id.id) + tuple(
                    al[al_field].id or False for _seg, al_field in segments)
                raised, released = by_key.get(key, (0.0, 0.0))
                if al.amount > 0:
                    raised += al.amount
                else:
                    released += -al.amount
                by_key[key] = (raised, released)

            for rec in plan_lines:
                key = (rec.company_id.id, rec.account_id.id) + tuple(
                    rec[seg].id or False for seg, _al_field in segments)
                result[rec.id] = by_key.get(key, (0.0, 0.0))
        return result

 
    
    # @api.depends('account_id', 'segment1', 'plan_id.fiscal_year_id', 'plan_id.plan_type')
    # def _compute_actual_budget(self):
    #     MoveLine = self.env['account.move.line']
    #     PartialReconcile = self.env['account.partial.reconcile']

    #     for rec in self:
    #         fy = rec.plan_id.fiscal_year_id if rec.plan_id else False
    #         if not (fy and fy.date_from and fy.date_to and rec.account_id and rec.segment1):
    #             rec.actual_budget = 0.0
    #             continue

    #         move_type = 'out_invoice' if rec.plan_id.plan_type == 'revenue' else 'in_invoice'

    #         matching_lines = MoveLine.search([
    #             ('move_id.move_type', '=', move_type),
    #             ('parent_state', '=', 'posted'),
    #             ('move_id.segment1', '=', rec.segment1.id),
    #             '|',
    #             '&', ('real_account_id', '!=', False), ('real_account_id', '=', rec.account_id.id),
    #             '&', ('real_account_id', '=', False), ('account_id', '=', rec.account_id.id),
    #         ])

    #         if not matching_lines:
    #             rec.actual_budget = 0.0
    #             continue

    #         moves = matching_lines.mapped('move_id')
    #         all_invoice_lines = moves.mapped('line_ids')

    #         partials = PartialReconcile.search([
    #             '|',
    #             ('debit_move_id', 'in', all_invoice_lines.ids),
    #             ('credit_move_id', 'in', all_invoice_lines.ids),
    #         ])

    #         total_paid = 0.0
    #         for move in moves:
    #             m_matching_lines = matching_lines.filtered(lambda l: l.move_id == move)
    #             m_total_expense = sum(
    #                 abs(l.balance) for l in move.line_ids
    #                 if l.account_id.account_type not in ('asset_receivable', 'liability_payable') and not l.display_type
    #             )
    #             if not m_total_expense:
    #                 m_total_expense = sum(abs(l.balance) for l in m_matching_lines) or 1.0
    #             m_matching_amount = sum(abs(l.balance) for l in m_matching_lines)
    #             ratio = m_matching_amount / m_total_expense if m_total_expense else 1.0

    #             m_line_ids = set(move.line_ids.ids)
    #             m_partials = partials.filtered(lambda p: p.debit_move_id.id in m_line_ids or p.credit_move_id.id in m_line_ids)

    #             for partial in m_partials:
    #                 other_line = partial.credit_move_id if partial.debit_move_id in move.line_ids else partial.debit_move_id
    #                 pay_date = other_line.date if other_line else partial.max_date
    #                 if pay_date and fy.date_from <= pay_date <= fy.date_to:
    #                     total_paid += partial.amount * ratio

    #         rec.actual_budget = total_paid

    @api.depends('account_id', 'segment1', 'segment2', 'segment3', 'segment4',
                 'segment5', 'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
                 'plan_id.fiscal_year_id', 'plan_id.month_selection', 'plan_id.plan_type', 'plan_id.is_debt_plan')
    def _compute_prev_year_actual(self):
        """Fetch actual execution from the same calendar month in the previous fiscal year.
        Fetches utilized amount from T2 cash release for debt plans. Non-debt plans return 0.0."""
        FiscalYear = self.env['account.fiscal.year']
        T2Release = self.env['cash.release.t2']

        for rec in self:
            rec.prev_year_actual = 0.0

            plan = rec.plan_id
            if not plan or plan.plan_type != 'expenditure':
                continue

            fy = plan.fiscal_year_id
            cal_month = int(plan.month_selection) if plan.month_selection else 0
            
            if not (fy and fy.date_from and cal_month):
                continue

            if not plan.is_debt_plan or not rec.segment1:
                continue

            # ── Find the previous fiscal year for the same company ────────
            prev_fy = FiscalYear.search([
                ('company_id', '=', plan.company_id.id),
                ('date_to', '<', fy.date_from),
            ], order='date_to desc', limit=1)
            
            if not prev_fy:
                continue

            # ── Fetch from T2 Cash Release ────────
            t2_release = T2Release.search([
                ('fiscal_year_id', '=', prev_fy.id),
                ('month_selection', '=', str(cal_month)),
                ('company_id', '=', plan.company_id.id),
                ('state', 'in', ['approved', 'closed']),
            ], limit=1)

            if t2_release:
                t2_line = t2_release.line_ids.filtered(lambda l: l.segment1.id == rec.segment1.id)
                if t2_line:
                    rec.prev_year_actual = sum(t2_line.mapped('utilized_amount'))

    def _get_threshold_limit(self, company):
        """Value of the 'threshold_limit' setting for this company.
        Works whether the setting is stored as a system parameter
        (config_parameter=...) or as a company field (related='company_id.xxx')."""
        field = self.env['res.config.settings']._fields.get('threshold_limit')
        if not field:
            return 0.0

        # Case 1: setting stored as a system parameter
        if getattr(field, 'config_parameter', False):
            value = self.env['ir.config_parameter'].sudo().get_param(field.config_parameter)
            return float(value or 0.0)

        # Case 2: setting related to a company field (e.g. related='company_id.threshold_limit')
        related = field.related
        if isinstance(related, (list, tuple)):
            related = '.'.join(related)
        if related and related.startswith('company_id.'):
            company_field = related.split('.', 1)[1]
            return float(company.sudo().mapped(company_field)[0] or 0.0) if company else 0.0

        return 0.0

    @api.depends('account_id', 'segment1', 'segment2', 'segment3', 'segment4',
             'segment5', 'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
             'plan_id.fiscal_year_id', 'plan_id.month_selection', 'plan_id.plan_type', 'company_id')
    def _compute_uncommitted_po_balance(self):
        """Uncommitted PO Balance for a Monthly Cash Plan line.
        1. Find the confirmed POs of the plan's month.
        2. Keep only the POs whose amount is within the Threshold Limit (Settings);
           these POs create no commitment, so they are 'uncommitted'.
        3. From those POs, sum the lines with the same Account (or a child account)
           and the same Segments 1-10 as this line.
        """
        PurchaseOrder = self.env['purchase.order']
        Account = self.env['account.account']
        threshold_cache = {}   # company id -> threshold_limit
        for rec in self:
            rec.uncommitted_po_balance = 0.0
            plan = rec.plan_id
            # Only expenditure plans, and the line needs an account and company
            if not plan or plan.plan_type != 'expenditure' or not rec.account_id or not rec.company_id:
                continue
            # First and last day of the plan's month
            first, last = plan._month_bounds()
            if not first or not last:
                continue
            # Threshold Limit from Settings (read once per company)
            company_id = rec.company_id.id
            if company_id not in threshold_cache:
                threshold_cache[company_id] = rec._get_threshold_limit(rec.company_id)
            threshold_limit = threshold_cache[company_id]
            if threshold_limit <= 0:
                continue   # no threshold set -> no PO is below it
            # Step 1: confirmed POs of the plan's month
            pos = PurchaseOrder.search([
                ('state', '=', 'purchase'),
                ('company_id', '=', company_id),
                ('start_date', '>=', first),
            ])
            # Step 2: keep only the POs within the threshold limit
            below_threshold_pos = pos.filtered(lambda po: po.amount_untaxed <= threshold_limit)
            if not below_threshold_pos:
                continue
            # The line's account and all its child accounts
            child_account_ids = set(Account.search([('id', 'child_of', rec.account_id.id)]).ids)
            # The line's segment combination (segment1..segment10)
            rec_segments = tuple(rec[f'segment{i}'].id or False for i in range(1, 11))
            # Step 3: sum the matching lines of the below-threshold POs
            total = 0.0
            for po_line in below_threshold_pos.mapped('order_line'):
                account = po_line.budget_code_id
                if not account or account.id not in child_account_ids:
                    continue
                po_segments = tuple(po_line[f'segment{i}'].id or False for i in range(1, 11))
                if po_segments == rec_segments:
                    total += po_line.price_subtotal
            rec.uncommitted_po_balance = total













    
    @api.depends(
        'plan_id.source_annual_plan_id', 'plan_id.month_index',
        'plan_id.fiscal_year_id', 'plan_id.month_selection',
        'plan_id.segment1', 'plan_id.tier', 'plan_id.plan_type',
        'plan_id.is_debt_plan',
        'account_id', 'segment1', 'segment2', 'segment3', 'segment4',
        'segment5', 'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
    )

    @api.constrains('planned_amount', 'approved_budget')
    def _check_no_negative_amount(self):
        """Amounts entered on a line can't be below zero."""
        labels = {
            'planned_amount': _('Planned Amount'),
            'approved_budget': _('Annual Budget'),
        }
        for line in self:
            rounding = line.currency_id.rounding or 0.01
            for field_name, label in labels.items():
                if float_compare(line[field_name] or 0.0, 0.0, precision_rounding=rounding) < 0:
                    if field_name == 'approved_budget' and line.plan_id.plan_type == 'revenue':
                        label = _('Annual Revenue')
                    raise ValidationError(_(
                        "%(label)s must be a positive amount.\n\n"
                        "Account %(account)s: %(amount)s"
                    ) % {
                        'label': label,
                        'account': line.account_id.display_name or _('(no account)'),
                        'amount': line.currency_id.format(line[field_name]),
                    })

    # @api.constrains('planned_amount', 'quarter_cash_plan_balance')
    # def _check_planned_amount_limit(self):
    #     for line in self:
    #         if line.plan_id.state in ['approved', 'closed']:
    #             continue
    #         if not line.account_id:
    #             continue
    #         # Without a Source Annual Plan the quarter balance cannot be
    #         # worked out (it is 0 for "unknown", not "nothing left"), e.g. on
    #         # Reset to Draft of a plan made without one.
    #         if not line.plan_id.source_annual_plan_id:
    #             continue
    #         if line.planned_amount > line.quarter_cash_plan_balance:
    #             raise ValidationError(_(
    #                 "The Planned Amount (%(planned)s) cannot exceed the "
    #                 "Quarter Cash Plan Balance (%(balance)s) for Account %(account)s."
    #             ) % {
    #                 'planned': line.planned_amount,
    #                 'balance': line.quarter_cash_plan_balance,
    #                 'account': line.account_id.display_name,
    #             })
    
    @api.constrains('planned_amount', 'quarter_cash_plan_balance')
    def _check_planned_amount_limit(self):
        for line in self:
            if line.plan_id.state in ['approved', 'closed']:
                continue

            if not line.account_id:
                continue

            # Without a Source Annual Plan, the quarter balance cannot be
            # calculated (it is 0 for "unknown", not "nothing left"), e.g. on
            # Reset to Draft of a plan created without one.
            if not line.plan_id.source_annual_plan_id:
                continue

            # First month of a quarter: generated by the system from the
            # Annual Cash Plan (on Consolidated Cash Plan approval), so skip
            # validation.
            if line.plan_id._fy_month_index() % 3 == 1:
                continue

            if line.planned_amount > line.quarter_cash_plan_balance:
                raise ValidationError(_(
                    "The Planned Amount (%(planned)s) cannot exceed the "
                    "Quarter Cash Plan Balance (%(balance)s) for Account %(account)s."
                ) % {
                    'planned': line.planned_amount,
                    'balance': line.quarter_cash_plan_balance,
                    'account': line.account_id.display_name,
                })


    @api.depends(
        'account_id', 'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
        'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
        'plan_id.source_annual_plan_id', 'plan_id.month_index', 'plan_id.month_selection', 'plan_id.state'
    )
    def _compute_quarter_balance(self):
        for rec in self:
            plan = rec.plan_id
            
            if plan.state in ['approved', 'closed'] and not self.env.context.get('force_quarter_recompute'):
                if rec.quarter_cash_plan_total or rec.quarter_cash_plan_balance:
                    rec.quarter_cash_plan_total = rec.quarter_cash_plan_total
                    rec.quarter_utilized_amount = rec.quarter_utilized_amount
                    rec.quarter_cash_plan_balance = rec.quarter_cash_plan_balance
                    continue

            m_idx = plan.month_index or plan._fy_month_index()
            seg1_id = rec.segment1.id if rec.segment1 else (plan.segment1.id if plan and plan.segment1 else False)
            line_key = (
                rec.account_id.id,
                seg1_id,
                rec.segment2.id if rec.segment2 else False,
                rec.segment3.id if rec.segment3 else False,
                rec.segment4.id if rec.segment4 else False,
                rec.segment5.id if rec.segment5 else False,
                rec.segment6.id if rec.segment6 else False,
                rec.segment7.id if rec.segment7 else False,
                rec.segment8.id if rec.segment8 else False,
                rec.segment9.id if rec.segment9 else False,
                rec.segment10.id if rec.segment10 else False,
            )
            total, utilized = plan._quarter_figures(line_key, month_index=m_idx) if plan else (0.0, 0.0)
            rec.quarter_cash_plan_total = total
            rec.quarter_utilized_amount = utilized
            rec.quarter_cash_plan_balance = rec.quarter_cash_plan_total - utilized

    @api.depends('planned_amount', 'account_id',
             'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
             'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
             'plan_id.month_selection', 'plan_id.fiscal_year_id')
    def _compute_remaining_amount(self):
        AccountMoveLine = self.env['account.move.line']
        for line in self:
            plan = line.plan_id
            if not (plan.fiscal_year_id and plan.fiscal_year_id.date_from
                    and plan.month_selection and line.account_id and line.segment1):
                line.remaining_amount = line.planned_amount
                continue
    
            fy = plan.fiscal_year_id
            cal_month = int(plan.month_selection)
            cal_year = (fy.date_from.year if cal_month >= fy.date_from.month
                        else fy.date_from.year + 1)
            date_start = date(cal_year, cal_month, 1)
            date_end = date(cal_year, cal_month, calendar.monthrange(cal_year, cal_month)[1])
    
            domain = [
                ('move_id.move_type', '=', 'in_invoice'),
                ('parent_state', '=', 'posted'),
                ('move_id.invoice_date', '>=', date_start),
                ('move_id.invoice_date', '<=', date_end),
                '|',
                '&', ('real_account_id', '!=', False), ('real_account_id', '=', line.account_id.id),
                '&', ('real_account_id', '=', False), ('account_id', '=', line.account_id.id),
            ]
            for i in range(1, 11):
                seg = line[f'segment{i}']
                domain.append((f'move_id.segment{i}', '=', seg.id if seg else False))
    
            consumed_lines = AccountMoveLine.search(domain)
            line.remaining_amount = line.planned_amount - sum(consumed_lines.mapped('price_subtotal'))

    def _get_effective_annual_plan(self):
        """Return the source Annual Cash Plan for this line's plan,
        resolving from plan_id or search if not yet stored."""
        self.ensure_one()
        plan = self.plan_id
        if not plan and self.env.context.get('default_plan_id'):
            plan = self.env['monthly.cash.plan'].browse(self.env.context['default_plan_id'])
        if not plan:
            return self.env['annual.cash.plan']
        if plan.source_annual_plan_id:
            return plan.source_annual_plan_id

        # Fallback search if not stored yet on the plan
        is_debt = plan.is_debt_plan or self.env.context.get('default_is_debt_plan', False)
        plan_type = plan.plan_type or self.env.context.get('default_plan_type')
        seg1 = self.segment1 or plan.segment1
        fy = plan.fiscal_year_id

        if is_debt:
            if not (fy and seg1 and plan_type):
                return self.env['annual.cash.plan']
            return self.env['annual.cash.plan'].search([
                ('fiscal_year_id', '=', fy.id),
                ('segment1',       '=', seg1.id),
                ('plan_type',      '=', plan_type),
                ('is_debt_plan',   '=', True),
                ('company_id',     '=', (plan.company_id or self.env.company).id),
                ('state',          '=', 'approved'),
                ('active',         '=', True),
            ], order='version desc', limit=1)
        else:
            tier = plan.tier or self.env.context.get('default_tier')
            if not (fy and seg1 and plan_type and tier):
                return self.env['annual.cash.plan']
            return self.env['annual.cash.plan'].search([
                ('fiscal_year_id', '=', fy.id),
                ('segment1',       '=', seg1.id),
                ('plan_type',      '=', plan_type),
                ('is_debt_plan',   '=', False),
                ('tier',           '=', tier),
                ('company_id',     '=', (plan.company_id or self.env.company).id),
                ('state',          '=', 'approved'),
                ('active',         '=', True),
            ], order='version desc', limit=1)

    def _validate_account(self):
        """Validate that the line's account exists in:
        1. The corresponding Annual Cash Plan (ACP).
        2. The relevant T1 and T2 Budget Distribution.
        """
        self.ensure_one()
        if not self.account_id:
            return

        annual = self._get_effective_annual_plan()
        plan = self.plan_id
        if not annual:
            org_name = (plan.segment1.display_name if plan and plan.segment1 else '') or (self.segment1.display_name if self.segment1 else '')
            fy_name = (plan.fiscal_year_id.name if plan and plan.fiscal_year_id else '')
            raise ValidationError(_(
                "No approved Annual Cash Plan found for Organisation '%(org)s' in Fiscal Year '%(fy)s'.\n\n"
                "A Monthly Cash Plan requires an approved Annual Cash Plan before accounts can be selected."
            ) % {'org': org_name, 'fy': fy_name})

        # 1. Validate that the account exists in the corresponding Annual Cash Plan (ACP) lines
        acp_accounts = annual.line_ids.with_context(show_parent_account=True).mapped('account_id')
        if not acp_accounts:
            raise ValidationError(_(
                "The corresponding Annual Cash Plan '%(acp)s' has no lines.\n\n"
                "Please ensure lines are planned in the Annual Cash Plan before adding Monthly Cash Plan lines."
            ) % {
                'acp': annual.name or annual.display_name,
            })
        if self.account_id not in acp_accounts:
            raise ValidationError(_(
                "Account '%(account)s' is not part of the corresponding Annual Cash Plan '%(acp)s'.\n\n"
                "When selecting an account for a Monthly Cash Plan line, the account must exist in the Annual Cash Plan."
            ) % {
                'account': self.account_id.display_name,
                'acp': annual.name or annual.display_name,
            })

        # 2. Validate that the account exists in the relevant T1 and T2 Budget Distribution
        dist_account_ids = annual._budget_distribution_account_ids()
        if self.account_id.id not in dist_account_ids:
            tier_label = (
                _('Debt')
                if annual.is_debt_plan
                else dict(annual._fields['tier'].selection).get(annual.tier, annual.tier or 'T1/T2')
            )
            org_name = annual.segment1.display_name or (plan.segment1.display_name if plan and plan.segment1 else '')
            fy_name = annual.fiscal_year_id.name or (plan.fiscal_year_id.name if plan and plan.fiscal_year_id else '')
            if not dist_account_ids:
                raise ValidationError(_(
                    "Organisation '%(org)s' has no approved %(tier)s Budget Distribution for Fiscal Year %(fy)s.\n\n"
                    "Approve the relevant Budget Distribution before selecting accounts."
                ) % {
                    'org': org_name,
                    'tier': tier_label,
                    'fy': fy_name,
                })
            raise ValidationError(_(
                "Account '%(account)s' is not part of the relevant %(tier)s Budget Distribution for Organisation '%(org)s' in Fiscal Year %(fy)s.\n\n"
                "Only accounts distributed to this organisation can be used."
            ) % {
                'account': self.account_id.display_name,
                'tier': tier_label,
                'org': org_name,
                'fy': fy_name,
            })

    @api.onchange('account_id')
    def _onchange_account_id(self):
        """Immediately validate account existence in ACP and Budget Distribution
        when selected or changed in MCP lines, and auto-populate line fields."""
        if not self.account_id:
            return
        self._validate_account()

        # Auto-fill approved_budget and budget_ceiling_type_id from matching ACP line
        annual = self._get_effective_annual_plan()
        if annual:
            matching = annual.line_ids.filtered(lambda l: l.account_id == self.account_id)
            if self.segment1:
                seg_match = matching.filtered(lambda l: l.segment1 == self.segment1)
                matching = seg_match or matching
            if matching:
                acp_line = matching[0]
                if not self.approved_budget and acp_line.approved_budget:
                    self.approved_budget = acp_line.approved_budget
                if not self.budget_ceiling_type_id and acp_line.budget_ceiling_type_id:
                    self.budget_ceiling_type_id = acp_line.budget_ceiling_type_id

    @api.constrains('account_id', 'plan_id')
    def _check_account_in_budget_distribution(self):
        """A line can only use an account that exists in:
        1. The corresponding Annual Cash Plan (ACP).
        2. The relevant T1 and T2 Budget Distribution."""
        cached_annual = {}
        cached_acp_accounts = {}
        cached_dist_accounts = {}

        for line in self.filtered('account_id'):
            plan = line.plan_id
            if plan not in cached_annual:
                cached_annual[plan] = line._get_effective_annual_plan()
            annual = cached_annual[plan]

            if not annual:
                org_name = (plan.segment1.display_name if plan and plan.segment1 else '') or (line.segment1.display_name if line.segment1 else '')
                fy_name = (plan.fiscal_year_id.name if plan and plan.fiscal_year_id else '')
                raise ValidationError(_(
                    "No approved Annual Cash Plan found for Organisation '%(org)s' in Fiscal Year '%(fy)s'.\n\n"
                    "A Monthly Cash Plan requires an approved Annual Cash Plan before accounts can be selected."
                ) % {'org': org_name, 'fy': fy_name})

            if annual not in cached_acp_accounts:
                cached_acp_accounts[annual] = set(
                    annual.line_ids.with_context(show_parent_account=True).mapped('account_id').ids
                )
            if not cached_acp_accounts[annual]:
                raise ValidationError(_(
                    "The corresponding Annual Cash Plan '%(acp)s' has no lines.\n\n"
                    "Please ensure lines are planned in the Annual Cash Plan before adding Monthly Cash Plan lines."
                ) % {
                    'acp': annual.name or annual.display_name,
                })
            if line.account_id.id not in cached_acp_accounts[annual]:
                raise ValidationError(_(
                    "Account '%(account)s' is not part of the corresponding Annual Cash Plan '%(acp)s'.\n\n"
                    "Only accounts planned in the Annual Cash Plan can be used in the Monthly Cash Plan."
                ) % {
                    'account': line.account_id.display_name,
                    'acp': annual.name or annual.display_name,
                })

            if annual not in cached_dist_accounts:
                cached_dist_accounts[annual] = annual._budget_distribution_account_ids()
            dist_account_ids = cached_dist_accounts[annual]
            if line.account_id.id not in dist_account_ids:
                tier_label = (
                    _('Debt')
                    if annual.is_debt_plan
                    else dict(annual._fields['tier'].selection).get(annual.tier, annual.tier or 'T1/T2')
                )
                org_name = annual.segment1.display_name or (plan.segment1.display_name if plan else '')
                fy_name = annual.fiscal_year_id.name or (plan.fiscal_year_id.name if plan else '')
                if not dist_account_ids:
                    raise ValidationError(_(
                        "Organisation '%(org)s' has no approved %(tier)s Budget Distribution for Fiscal Year %(fy)s.\n\n"
                        "Approve the relevant Budget Distribution before selecting accounts."
                    ) % {
                        'org': org_name,
                        'tier': tier_label,
                        'fy': fy_name,
                    })
                raise ValidationError(_(
                    "Account '%(account)s' is not part of the relevant %(tier)s Budget Distribution for Organisation '%(org)s' in Fiscal Year %(fy)s.\n\n"
                    "Only accounts distributed to this organisation can be used."
                ) % {
                    'account': line.account_id.display_name,
                    'tier': tier_label,
                    'org': org_name,
                    'fy': fy_name,
                })

    def _default_segment1(self):
        plan_id = self.env.context.get('default_plan_id')
        if plan_id:
            plan = self.env['monthly.cash.plan'].browse(plan_id)
            return plan.segment1
        return False

    @api.onchange('plan_id')
    def _onchange_plan_id_segment1(self):
        if self.plan_id and self.plan_id.segment1:
            self.segment1 = self.plan_id.segment1


    def _is_past_month(self):
        self.ensure_one()
        plan = self.plan_id
        fy = plan.fiscal_year_id
        if not fy or not fy.date_from or not plan.month_selection:
            return False
        today = fields.Date.context_today(self)
        cal_month = int(plan.month_selection)
        fy_start_month = fy.date_from.month
        cal_year = (fy.date_from.year if cal_month >= fy_start_month
                    else fy.date_from.year + 1)
        return (cal_year, cal_month) < (today.year, today.month)

    def write(self, vals):
        if not self.env.context.get('bypass_past_month_check'):
            for rec in self:
                if rec._is_past_month():
                    raise UserError(_(
                        "Monthly Cash Plan for '%s' is in a past month "
                        "and cannot be edited."
                    ) % rec.plan_id.month_display)
        return super().write(vals)


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        ctx_tier = self.env.context.get('default_tier') or ''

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

                analytic_plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not analytic_plan or analytic_plan not in company_allowed_plans:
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

                node.set('string', analytic_plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    domain_parts = [
                        "('block_entries','=',False)",
                        "('plan_id.segments','=','segment1')",
                    ]
                    if ctx_tier == 'tier1':
                        domain_parts.append("('tier_type_id.tier','=','1')")
                    elif ctx_tier == 'tier2':
                        domain_parts.append("('tier_type_id.tier','=','2')")
                    node.set('domain', '[' + ','.join(domain_parts) + ']')
                else:
                    allowed_field = f'allowed_{field_name}_ids'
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
                            f"[('plan_id','=',{analytic_plan.id}),"
                            f"('block_entries','=',False)]",
                        )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res