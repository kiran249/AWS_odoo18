import json
import calendar
from datetime import date
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import date, timedelta


class CashLimitReleasePlan(models.Model):
    _name = 'cash.limit.release.plan'
    _description = 'Cash Limit Release Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'name desc'

    # ─────────────────────────────────────────────
    # Identity
    # ─────────────────────────────────────────────
    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        default='New',
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        readonly=True,
        store=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    state = fields.Selection([
        ('draft',            'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved',         'Approved'),
        ('cancelled',        'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    active = fields.Boolean(default=True)

    type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Plan Type', required=True, tracking=True)

    # ─────────────────────────────────────────────
    # Tier  (drives segment1 domain + MCP lookup)
    # ─────────────────────────────────────────────
    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', required=True, tracking=True)

    # ─────────────────────────────────────────────
    # Core selection fields
    # ─────────────────────────────────────────────
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organisation',
        required=True,
        tracking=True,
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )

    # ─────────────────────────────────────────────
    # Date range  (strictly within one calendar month)
    # ─────────────────────────────────────────────
    date_from = fields.Date(
        string='From Date',
        required=True,
        tracking=True,
    )
    date_to = fields.Date(
        string='To Date',
        required=True,
        tracking=True,
    )

    # ─────────────────────────────────────────────
    # Linked Monthly Cash Plan
    # ─────────────────────────────────────────────
    monthly_cash_plan_id = fields.Many2one(
        'monthly.cash.plan',
        string='Monthly Cash Plan',
        tracking=True,
        copy=False,
        help='Automatically resolved from Fiscal Year, Organisation, Tier, '
             'and the month derived from the From/To dates.',
    )
    monthly_cash_plan_domain = fields.Char(
        compute='_compute_monthly_cash_plan_domain',
        store=False,
    )

    # Human-readable label for easy reference in lists
    month_display = fields.Char(
        string='Month',
        related='monthly_cash_plan_id.month_display',
        store=True,
        readonly=True,
    )

    # ─────────────────────────────────────────────
    # Amount fields
    # ─────────────────────────────────────────────
    monthly_planned_amount = fields.Monetary(
        string='Monthly Planned Amount',
        readonly=True,
        store=True,
        compute='_compute_monthly_planned_amount',
        help='Total amount planned for the selected Organisation in the linked '
         'approved Monthly Cash Plan for the selected month.'
    )
    utilised_amount = fields.Monetary(
        string='Previous Release Amount',
        readonly=True,
        store=True,
        compute='_compute_utilised_amount',
        help='Sum of utilised amounts from the linked Monthly Cash Plan lines '
             'that belong to the selected Organisation.',
    )
    release_amount = fields.Monetary(
        string='Original Release Amount',
        tracking=True,
        help='The amount originally released / authorised for this period.',
    )
    
    adjustment_ids = fields.One2many(
        'cash.limit.adjustment',
        'release_plan_id',
        string='Adjustments'
    )
    
    total_adjustment_amount = fields.Monetary(
        string='Total Adjustment Amount',
        compute='_compute_adjusted_release_amount',
        store=True,
        help='Sum of all Approved "Increases" - Sum of all Approved "Decreases" linked to this plan.',
    )
    
    adjusted_release_amount = fields.Monetary(
        string='Adjusted Release Amount',
        compute='_compute_adjusted_release_amount',
        store=True,
        help='Original Release Amount + Total Adjustment Amount',
    )
    
    variance_amount = fields.Monetary(
        string='Unreleased Amount',
        compute='_compute_variance_amount',
        store=True,
        help='Monthly Planned Amount minus Original Release Amount. '
             'Negative means the release exceeds the plan.',
    )



    month_index = fields.Integer(
        string='Month (FY Position)',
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
    )

    tier1_release_amount = fields.Monetary(
        string='Tier 1 Release Amount',
        compute='_compute_tier1_release_amount',
        store=True,
        tracking=True,
    )

    weekly_utilized_amount = fields.Monetary(
        string='Utilized Amount',
        compute='_compute_weekly_utilized_amount',
        help='Total posted vendor payments whose bill invoice date falls '
            'within this week\'s date range, for this Organisation.',
    )

    previous_pending_amount = fields.Monetary(
        string='Previous Plan Carry Forward',
        compute='_compute_weekly_balance',
        help='Balance carried forward from the immediately preceding approved release '
         'plan for the same Organisation, Tier, Fiscal Year, and month.'
    )

    weekly_balance = fields.Monetary(
        string='Balance Available for Payment',
        compute='_compute_weekly_balance',
        help='(Adjusted Release Amount -  Utilized Amount) + the '
            'previous week\'s Weekly Balance carried forward. This is the '
            'actual ceiling available for new vendor payments.',
    )

    # @api.depends('date_from', 'date_to', 'segment1', 'state', 'release_amount')
    # def _compute_weekly_utilized_amount(self):
    #     Payment = self.env['account.payment']
    #     for rec in self:
    #         if rec.state != 'approved' or not (rec.date_from and rec.date_to and rec.segment1):
    #             rec.weekly_utilized_amount = 0.0
    #             continue
    #         payments = Payment.search([
    #             ('state', '=', 'paid'),
    #             ('payment_type', '=', 'outbound'),
    #             ('reconciled_bill_ids.invoice_date', '>=', rec.date_from),
    #             ('reconciled_bill_ids.invoice_date', '<=', rec.date_to),
    #             ('reconciled_bill_ids.segment1', '=', rec.segment1.id),
    #         ])
    #         rec.weekly_utilized_amount = sum(payments.mapped('amount'))
    
    @api.depends('tier', 'segment1', 'fiscal_year_id', 'month_selection', 'date_from', 'company_id', 'state','release_amount')
    def _compute_tier1_release_amount(self):
        for rec in self:
            rec.tier1_release_amount = 0.0
            if rec.tier != 'tier2':
                continue
            if not (rec.segment1 and rec.fiscal_year_id and rec.month_selection and rec.date_from):
                continue
    
            t1_plans = self.env['cash.limit.release.plan'].search([
                ('id', '!=', rec._origin.id if rec._origin else rec.id),
                ('tier', '=', 'tier1'),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('month_selection', '=', rec.month_selection),
                ('date_from', '=', rec.date_from),
                ('company_id', '=', rec.company_id.id),
                ('state', 'not in', ['cancelled']),
            ])
            for t1 in t1_plans:
                is_child = self.env['account.analytic.account'].search_count([
                    ('id', '=', rec.segment1.id),
                    ('id', 'child_of', t1.segment1.id),
                    ('id', '!=', t1.segment1.id),
                ])
                if is_child:
                    rec.tier1_release_amount = t1.adjusted_release_amount
                    break
                
    @api.depends('date_from', 'date_to', 'segment1', 'state', 'release_amount')
    def _compute_weekly_utilized_amount(self):
        Payment = self.env['account.payment']
        for rec in self:
            if rec.state != 'approved' or not (rec.date_from and rec.date_to and rec.segment1):
                rec.weekly_utilized_amount = 0.0
                continue
            payments = Payment.search([
                ('state', 'in', ('in_process', 'paid')),
                ('payment_type', '=', 'outbound'),
                ('date', '>=', rec.date_from),
                ('date', '<=', rec.date_to),
                ('segment1', '=', rec.segment1.id),
            ])
            rec.weekly_utilized_amount = sum(payments.mapped('amount'))

    def _all_weekend_days(self, start, end):
        """True if every date in [start, end] inclusive is a Saturday or Sunday."""
        current = start
        while current <= end:
            if current.weekday() not in (5, 6):  # Mon=0 ... Sat=5, Sun=6
                return False
            current += timedelta(days=1)
        return True
    
    def _get_previous_week_plan(self):
        """Immediately preceding approved week, same Organisation/Tier/FY/Month."""
        self.ensure_one()
        if not (self.segment1 and self.fiscal_year_id and self.month_selection and self.date_from):
            return self.browse()
        return self.search([
            ('id', '!=', self._origin.id if self._origin else self.id),
            ('segment1', '=', self.segment1.id),
            ('tier', '=', self.tier),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('month_selection', '=', self.month_selection),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
            ('date_from', '<', self.date_from),
        ], order='date_from desc', limit=1)

    @api.depends('adjusted_release_amount', 'weekly_utilized_amount', 'date_from', 'segment1', 'state')
    def _compute_weekly_balance(self):
        for rec in self:
            previous_plan = rec._get_previous_week_plan()
            carried_forward = previous_plan.weekly_balance if previous_plan else 0.0
            rec.previous_pending_amount = carried_forward
            
            if rec.state != 'approved':
                rec.weekly_balance = 0.0
                continue
                
            this_week_net = rec.adjusted_release_amount - rec.weekly_utilized_amount
            rec.weekly_balance = this_week_net + carried_forward


    # @api.model
    # def _get_month_selection(self):
    #     """
    #     Returns only allowed months from current quarter.
    #     """

    #     today = fields.Date.context_today(self)

    #     fy_id = self.env.context.get('default_fiscal_year_id')

    #     if fy_id:
    #         fy = self.env['account.fiscal.year'].browse(fy_id)
    #         valid_months = set(self._get_allowed_cal_months(fy))
    #     else:
    #         q_start = ((today.month - 1) // 3) * 3 + 1
    #         valid_months = {q_start, q_start + 1, q_start + 2}

    #     active_id = self.env.context.get('active_id')

    #     if active_id:
    #         try:
    #             record = self.env['cash.limit.release.plan'].browse(active_id)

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
        """See monthly.cash.plan._get_month_selection for why this must
        always return all 12 months regardless of quarter/context."""
        return [(str(m), calendar.month_name[m]) for m in range(1, 13)]

    
    @api.onchange('month_selection', 'fiscal_year_id')
    def _onchange_validate_month_selection(self):
        if not self.month_selection or not self.fiscal_year_id:
            return
        allowed_months = self._get_allowed_cal_months()
        cal_month = int(self.month_selection)
        if cal_month not in allowed_months:
            month_names = [calendar.month_name[m] for m in allowed_months]
            self.month_selection = False
            return {
                'warning': {
                    'title': _('Invalid Month'),
                    'message': _(
                        "Only the following months can be planned right now:\n\n%s."
                    ) % ', '.join(month_names),
                }
            }


    def _get_t1_date_to_cap(self):
        """
        For a Tier 2 plan, find the Tier 1 plan where:
        - self.segment1 is a child (any depth) of the T1 plan's segment1
        - T1's date_from == self.date_from  (same release window start)
        - Same fiscal year, month, company, not cancelled

        Returns the T1 plan's date_to, or False if none found.
        """
        self.ensure_one()
        if self.tier != 'tier2':
            return False
        if not (self.segment1 and self.fiscal_year_id and self.month_selection and self.date_from):
            return False

        # Use child_of on T1 segment1 — Odoo resolves any depth automatically.
        # Strategy: fetch all T1 plans for this FY/month/company, then filter
        # those whose segment1 is an ancestor of self.segment1 using child_of
        # (we invert: get all T1 segments, check if self.segment1 is child_of each).

        t1_plans = self.env['cash.limit.release.plan'].search([
            ('id',              '!=', self._origin.id if self._origin else self.id),
            ('tier',            '=',  'tier1'),
            ('fiscal_year_id',  '=',  self.fiscal_year_id.id),
            ('month_selection', '=',  self.month_selection),
            ('date_from',       '=',  self.date_from),
            ('company_id',      '=',  self.env.company.id),
            ('state',           'not in', ['cancelled']),
        ])

        print("===============================", t1_plans)
        if not t1_plans:
            return False

        # Among those T1 plans, find one whose segment1 is an ancestor of self.segment1.
        # We use child_of: self.segment1 child_of t1_plan.segment1
        for t1 in t1_plans:
            is_child = self.env['account.analytic.account'].search_count([
                ('id',        '=',        self.segment1.id),
                ('id', 'child_of', t1.segment1.id),
                ('id',        '!=',       t1.segment1.id),   # must be a strict child, not itself
            ])
            if is_child:
                return t1.date_to

        return False
    
    def _get_current_quarter_cal_months(self, fy=None):
        """
        Returns calendar months of current quarter.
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


    def _get_allowed_cal_months(self, fy=None):
        """
        Allowed months based on current month position inside quarter.

        1st month -> only current month
        2nd month -> current + next
        3rd month -> only current month
        """

        fy = fy or self.fiscal_year_id

        if not fy or not fy.date_from:
            return list(range(1, 13))

        today = fields.Date.context_today(self)

        fy_start_month = fy.date_from.month

        current_fy_index = ((today.month - fy_start_month) % 12) + 1

        current_quarter = (current_fy_index - 1) // 3

        position_in_quarter = (current_fy_index - 1) % 3

        q_fy_indices = [
            current_quarter * 3 + 1,
            current_quarter * 3 + 2,
            current_quarter * 3 + 3,
        ]

        if position_in_quarter == 0:
            allowed_fy_indices = [q_fy_indices[0]]

        elif position_in_quarter == 1:
            allowed_fy_indices = [
                q_fy_indices[1],
                q_fy_indices[2]
            ]

        else:
            allowed_fy_indices = [q_fy_indices[2]]

        return [
            ((fy_start_month - 1 + idx - 1) % 12) + 1
            for idx in allowed_fy_indices
        ]
    
    @api.depends('fiscal_year_id', 'month_selection')
    def _compute_month_display(self):

        for rec in self:

            fy = rec.fiscal_year_id

            if fy and fy.date_from and rec.month_selection:

                cal_month = int(rec.month_selection)

                fy_start_month = fy.date_from.month

                cal_year = (
                    fy.date_from.year
                    if cal_month >= fy_start_month
                    else fy.date_from.year + 1
                )

                rec.month_display = (
                    f"{calendar.month_name[cal_month]} {cal_year}"
                )

                rec.month_index = (
                    ((cal_month - fy_start_month) % 12) + 1
                )

            else:
                rec.month_display = ''
                rec.month_index = 0

    
    @api.onchange('date_to')
    def _onchange_date_to(self):
        """
        1. date_to cannot be before date_from.
        2. date_to must stay within the same calendar month as date_from.
        3. For T2: if a T1 parent plan exists, date_to must equal T1's date_to exactly.
        """
        if not self.date_to:
            return

        # Rule 1 — cannot be before date_from
        if self.date_from and self.date_to < self.date_from:
            self.date_to = False
            return {
                'warning': {
                    'title': _('Invalid Date'),
                    'message': _("'To Date' cannot be before 'From Date'."),
                }
            }

        # Rule 2 — must be in the same calendar month as date_from
        if self.date_from and (
            self.date_to.month != self.date_from.month or
            self.date_to.year  != self.date_from.year
        ):
            self.date_to = False
            return {
                'warning': {
                    'title': _('Invalid Date'),
                    'message': _(
                        "'To Date' must be within the same calendar month "
                        "as 'From Date'."
                    ),
                }
            }

        # Rule 3 — T2 exact match enforcement
        if self.tier == 'tier2':
            cap = self._get_t1_date_to_cap()
            if cap and self.date_to != cap:
                self.date_to = cap
                return {
                    'warning': {
                        'title': _('To Date Fixed by Tier 1 Plan'),
                        'message': _(
                            "'To Date' must be exactly %s to match the "
                            "Tier 1 parent plan. It cannot be before or after that date."
                        ) % cap.strftime('%d/%m/%Y'),
                    }
                }
    
    @api.onchange('date_from', 'date_to', 'month_selection')
    def _onchange_dates_month_validation(self):

        if not self.month_selection:
            return

        selected_month = int(self.month_selection)

        for field_name in ['date_from', 'date_to']:

            field_value = self[field_name]

            if field_value and field_value.month != selected_month:

                self[field_name] = False

                return {
                    'warning': {
                        'title': _('Invalid Month'),
                        'message': _(
                            "Selected date must belong to %s."
                        ) % calendar.month_name[selected_month]
                    }
                }
    
    @api.constrains('tier', 'segment1', 'fiscal_year_id', 'month_selection', 'date_from', 'date_to', 'state')
    def _check_t2_date_to_within_t1(self):
        """
        Hard constraint for Tier 2:
        - date_to cannot be before date_from
        - If a T1 parent plan exists (same date_from, child segment),
            date_to must equal the T1 plan's date_to exactly.
        """
        for rec in self:
            if rec.state == 'cancelled':
                continue

            # Always enforce date_to >= date_from
            if rec.date_from and rec.date_to and rec.date_to < rec.date_from:
                raise ValidationError(_(
                    "'To Date' (%s) cannot be before 'From Date' (%s)."
                ) % (rec.date_to, rec.date_from))

            if rec.tier != 'tier2':
                continue
            if not (rec.segment1 and rec.fiscal_year_id and rec.month_selection
                    and rec.date_from and rec.date_to):
                continue

            t1_plans = self.env['cash.limit.release.plan'].search([
                ('id',              '!=', rec.id),
                ('tier',            '=',  'tier1'),
                ('fiscal_year_id',  '=',  rec.fiscal_year_id.id),
                ('month_selection', '=',  rec.month_selection),
                ('date_from',       '=',  rec.date_from),
                ('company_id',      '=',  rec.company_id.id),
                ('state',           'not in', ['cancelled']),
            ])

            for t1 in t1_plans:
                is_child = self.env['account.analytic.account'].search_count([
                    ('id', '=',        rec.segment1.id),
                    ('id', 'child_of', t1.segment1.id),
                    ('id', '!=',       t1.segment1.id),
                ])
                if is_child:
                    if rec.date_to != t1.date_to:
                        raise ValidationError(_(
                            "'To Date' for this Tier 2 plan must be exactly %s "
                            "to match the Tier 1 parent plan — it cannot be "
                            "before or after that date.\n\n"
                            "T2 Organisation : %s\n"
                            "T1 Organisation : %s\n"
                            "T1 'To Date'    : %s\n"
                            "Your 'To Date'  : %s"
                        ) % (
                            t1.date_to,
                            rec.segment1.display_name,
                            t1.segment1.display_name,
                            t1.date_to,
                            rec.date_to,
                        ))
                    print("-----------------------------------ti",t1,t1.date_to,t1.release_amount)
                    break  # matched and passed — no need to check further T1 plans
    # ─────────────────────────────────────────────
    # Computed domain helpers
    # ─────────────────────────────────────────────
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

    @api.depends('fiscal_year_id', 'segment1', 'date_from', 'tier')
    def _compute_monthly_cash_plan_domain(self):
        for rec in self:
            if rec.fiscal_year_id and rec.segment1 and rec.date_from and rec.tier:
                month_str = str(rec.date_from.month)
                rec.monthly_cash_plan_domain = json.dumps([
                    ('fiscal_year_id',  '=', rec.fiscal_year_id.id),
                    ('segment1',        '=', rec.segment1.id),
                    ('month_selection', '=', month_str),
                    ('tier',            '=', rec.tier),
                    ('state',           '=', 'approved'),
                    ('company_id',      '=', rec.company_id.id),
                ])
            else:
                # Return a domain that matches nothing — never bare False
                rec.monthly_cash_plan_domain = json.dumps([('id', '=', 0)])

    # ─────────────────────────────────────────────
    # Computed amounts
    # ─────────────────────────────────────────────
    @api.depends('monthly_cash_plan_id', 'segment1','date_from','date_to')
    def _compute_monthly_planned_amount(self):
        for rec in self:
            if not rec.monthly_cash_plan_id:
                rec.monthly_planned_amount = 0.0
                continue
            lines = rec.monthly_cash_plan_id.line_ids.filtered(
                lambda l: l.segment1 == rec.segment1
            )
            rec.monthly_planned_amount = sum(lines.mapped('planned_amount'))

    @api.depends(
        'monthly_cash_plan_id',
        'segment1',
        'date_from',
        'date_to',
        'month_selection',
    )
    def _compute_utilised_amount(self):

        for rec in self:

            rec.utilised_amount = 0.0

            if not rec.monthly_cash_plan_id:
                continue

            previous_plans = self.search([
                ('id', '!=', rec.id),
                ('segment1', '=', rec.segment1.id),
                ('tier', '=', rec.tier),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('month_selection', '=', rec.month_selection),
                ('state', '!=', 'cancelled'),
                ('date_to', '<', rec.date_from),
            ])
            rec.utilised_amount = sum(previous_plans.mapped('adjusted_release_amount'))

    @api.depends('monthly_planned_amount', 'adjusted_release_amount', 'utilised_amount', 'tier1_release_amount')
    def _compute_variance_amount(self):
        for rec in self:
            if rec.tier == 'tier1':
                total = rec.adjusted_release_amount + rec.utilised_amount
                rec.variance_amount = (
                    rec.monthly_planned_amount
                    - total
                )
            elif rec.tier == 'tier2':
                rec.variance_amount = rec.tier1_release_amount - rec.adjusted_release_amount
            else:
                rec.variance_amount = 0.0
 
    @api.depends('adjustment_ids.state', 'adjustment_ids.adjustment_amount', 'adjustment_ids.adjustment_type', 'release_amount')
    def _compute_adjusted_release_amount(self):
        for rec in self:
            total_adj = 0.0
            for adj in rec.adjustment_ids.filtered(lambda a: a.state == 'approved'):
                if adj.adjustment_type == 'increase':
                    total_adj += adj.adjustment_amount
                elif adj.adjustment_type == 'decrease':
                    total_adj -= adj.adjustment_amount
            rec.total_adjustment_amount = total_adj
            rec.adjusted_release_amount = rec.release_amount + total_adj
            
    # ─────────────────────────────────────────────
    # Auto-resolve Monthly Cash Plan on field change
    # ─────────────────────────────────────────────
    def _resolve_monthly_cash_plan(self):
        """Find and set the matching approved Monthly Cash Plan."""
        self.ensure_one()
        self.monthly_cash_plan_id = False

        if not (self.fiscal_year_id and self.segment1 and self.tier):
            return

        month_str = str(self.month_selection)
        plan = self.env['monthly.cash.plan'].search([
            ('fiscal_year_id',  '=', self.fiscal_year_id.id),
            ('segment1',        '=', self.segment1.id),
            ('month_selection', '=', self.month_selection),
            ('tier',            '=', self.tier),
            ('state',           '=', 'approved'),
            ('plan_type',      '=', self.type),
            ('company_id',      '=', self.env.company.id),
        ], limit=1)
        print("-------------------------------plan",plan)
        self.monthly_cash_plan_id = plan or False

    @api.onchange('tier')
    def _onchange_tier(self):
        """Reset dependent fields when tier changes."""
        self.segment1 = False
        self.monthly_cash_plan_id = False

    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id(self):
        self.segment1 = False
        self.date_from = False
        self.date_to = False
        self.monthly_cash_plan_id = False

    @api.onchange('month_selection')
    def _onchange_month_selection(self):
        self.monthly_cash_plan_id = False
        self._resolve_monthly_cash_plan()

    @api.onchange('segment1')
    def _onchange_segment1(self):
        self.monthly_cash_plan_id = False
        self._resolve_monthly_cash_plan()

    @api.onchange('date_from','date_to')
    def _onchange_date_from(self):
        """
        1. Clear date_to if it drifted to a different month.
        2. Default date_to to end-of-month.
        3. For T2: if a T1 parent plan exists, override date_to with the
        exact T1 date_to (cap takes priority over end-of-month default).
        4. Resolve the linked Monthly Cash Plan.
        """
        if not self.date_from:
            self.date_to = False
            self.monthly_cash_plan_id = False
            return

        # Step 1 — clear date_to if it's in a different month
        if self.date_to and (
            self.date_to.month != self.date_from.month or
            self.date_to.year  != self.date_from.year
        ):
            self.date_to = False

        # Step 2 — default to end of month
        if not self.date_to:
            last_day = calendar.monthrange(
                self.date_from.year, self.date_from.month
            )[1]
            self.date_to = date(self.date_from.year, self.date_from.month, last_day)

        # Step 3 — T2 cap: exact T1 date_to overrides the end-of-month default
        if self.tier == 'tier2':
            cap = self._get_t1_date_to_cap()
            if cap:
                if self.date_to != cap:
                    self.date_to = cap

        # Step 4 — resolve linked monthly cash plan
        self._resolve_monthly_cash_plan()


    @api.onchange('segment1', 'fiscal_year_id', 'month_selection')
    def _onchange_apply_t1_date_to_cap(self):
        """
        Re-apply T1 cap when segment, fiscal year, or month changes.
        date_from changes are handled inside _onchange_date_from.
        """
        if self.tier != 'tier2' or not self.date_from:
            return

        cap = self._get_t1_date_to_cap()
        if not cap:
            return

        if self.date_to != cap:
            self.date_to = cap
            return {
                'warning': {
                    'title': _('To Date Fixed by Tier 1 Plan'),
                    'message': _(
                        "A Tier 1 plan exists for the parent organisation of '%s'.\n\n"
                        "'To Date' has been fixed to %s and cannot be changed."
                    ) % (
                        self.segment1.display_name,
                        cap.strftime('%d/%m/%Y'),
                    ),
                }
            }
    
    @api.onchange('date_to')
    def _onchange_date_to(self):
        """Keep date_to within the same month as date_from."""
        if self.date_to and self.date_from:
            if self.date_to.month != self.date_from.month or \
               self.date_to.year != self.date_from.year:
                self.date_to = False
                return {
                    'warning': {
                        'title': _('Invalid Date'),
                        'message': _(
                            "'To Date' must be within the same calendar month "
                            "as 'From Date'."
                        ),
                    }
                }

    # ─────────────────────────────────────────────
    # Constraints
    # ─────────────────────────────────────────────
    # @api.constrains('date_from', 'date_to')
    # def _check_dates(self):
    #     today = fields.Date.context_today(self)
    #     for rec in self:
    #         if not rec.date_from or not rec.date_to:
    #             continue

    #         # 1. from <= to
    #         if rec.date_from > rec.date_to:
    #             raise ValidationError(_(
    #                 "'From Date' (%s) cannot be after 'To Date' (%s)."
    #             ) % (rec.date_from, rec.date_to))

    #         # 2. Both dates must be in the same calendar month
    #         if (rec.date_from.year, rec.date_from.month) != \
    #            (rec.date_to.year,   rec.date_to.month):
    #             raise ValidationError(_(
    #                 "'From Date' and 'To Date' must be within the same "
    #                 "calendar month. Got %s to %s."
    #             ) % (rec.date_from, rec.date_to))

    #         # 3. No past months
    #         plan_month = (rec.date_from.year, rec.date_from.month)
    #         current_month = (today.year, today.month)
    #         if plan_month < current_month:
    #             raise ValidationError(_(
    #                 "Cannot create a Cash Limit Release Plan for a past month "
    #                 "(%s %s). Only the current or a future month is allowed."
    #             ) % (calendar.month_name[rec.date_from.month], rec.date_from.year))

    #         # 4. date_to must not exceed the actual last day of the month
    #         last_day = calendar.monthrange(
    #             rec.date_from.year, rec.date_from.month
    #         )[1]
    #         if rec.date_to.day > last_day or rec.date_from.day < 1:
    #             raise ValidationError(_(
    #                 "Dates must be within the valid day range (1-%d) "
    #                 "for the selected month."
    #             ) % last_day)

    @api.constrains(
        'fiscal_year_id', 'segment1', 'tier',
        'date_from', 'date_to', 'company_id', 'state',
    )
    def _check_no_overlap(self):
        """
        Cash Limit Release Plans for the same Organisation + Tier + Company +
        Fiscal Year must be strictly sequential and non-overlapping within a
        calendar month — e.g. 1-10, 11-20, 21-31 — not 1-10, 10-20 (overlap).
        Gaps ARE allowed, but only if every skipped day is a Saturday/Sunday —
        e.g. Fri (ending a week) -> Mon (starting the next) is fine since Sat/Sun
        are simply not part of any release window.
        """
        for rec in self:
            if rec.state == 'cancelled' or not rec.date_from or not rec.date_to:
                continue

            # ── Plain overlap check (hard safety net) ─────────────────────
            overlapping = self.search([
                ('id',             '!=', rec.id),
                ('segment1',       '=',  rec.segment1.id),
                ('tier',           '=',  rec.tier),
                ('company_id',     '=',  rec.company_id.id),
                ('fiscal_year_id', '=',  rec.fiscal_year_id.id),
                ('state',          '!=', 'cancelled'),
                ('date_from',      '<=', rec.date_to),
                ('date_to',        '>=', rec.date_from),
            ])
            if overlapping:
                existing = overlapping[0]
                raise ValidationError(_(
                    "The date range %(from)s to %(to)s overlaps with an "
                    "existing Cash Limit Release Plan (%(name)s: %(ex_from)s "
                    "to %(ex_to)s) for organisation '%(org)s' (%(tier)s).\n\n"
                    "Please adjust the dates or cancel the conflicting plan first."
                ) % {
                    'from':    rec.date_from,
                    'to':      rec.date_to,
                    'name':    existing.name,
                    'ex_from': existing.date_from,
                    'ex_to':   existing.date_to,
                    'org':     rec.segment1.display_name,
                    'tier':    dict(rec._fields['tier'].selection).get(rec.tier, rec.tier),
                })

            # ── Sequential enforcement within the same month, weekend-tolerant ──
            siblings_same_month = self.search([
                ('id',             '!=', rec.id),
                ('segment1',       '=',  rec.segment1.id),
                ('tier',           '=',  rec.tier),
                ('company_id',     '=',  rec.company_id.id),
                ('fiscal_year_id', '=',  rec.fiscal_year_id.id),
                ('state',          '!=', 'cancelled'),
            ]).filtered(
                lambda s: s.date_from
                and s.date_from.month == rec.date_from.month
                and s.date_from.year  == rec.date_from.year
            )

            if siblings_same_month:
                latest_end = max(siblings_same_month.mapped('date_to'))
                expected_start = latest_end + timedelta(days=1)

                if rec.date_from < expected_start:
                    # Already caught by the overlap check above in practice,
                    # but guard defensively in case of same-day edge cases.
                    raise ValidationError(_(
                        "Cash Limit Release Plans must be created "
                        "sequentially with no overlap.\n\n"
                        "The latest existing plan for this Organisation/Tier "
                        "ends on %(latest_end)s, but this one starts on "
                        "%(actual)s."
                    ) % {
                        'latest_end': latest_end,
                        'actual':     rec.date_from,
                    })

                if rec.date_from != expected_start:
                    gap_start = expected_start
                    gap_end = rec.date_from - timedelta(days=1)
                    if not rec._all_weekend_days(gap_start, gap_end):
                        raise ValidationError(_(
                            "Cash Limit Release Plans must be created "
                            "sequentially with no gaps, e.g. 1-10, 11-20, "
                            "21-31 — unless the skipped days are entirely "
                            "weekend (Saturday/Sunday).\n\n"
                            "The latest existing plan for this Organisation/Tier "
                            "ends on %(latest_end)s. The next plan must start on "
                            "%(expected)s (or the next non-weekend day after "
                            "it), but this one starts on %(actual)s."
                        ) % {
                            'latest_end': latest_end,
                            'expected':   expected_start,
                            'actual':     rec.date_from,
                        })

    @api.constrains('release_amount', 'monthly_planned_amount', 'variance_amount')
    def _check_release_amount(self):
        for rec in self:

            if rec.release_amount < 0:
                raise ValidationError(
                    _("Release Amount cannot be negative.")
                )

            if rec.variance_amount < 0:
                raise ValidationError(_(
                    "You cannot release this much budget. The Unreleased Amount "
                    "would become negative (%s). This means your total releases "
                    "and adjustments exceed the Monthly Planned Amount of %s."
                ) % (
                    rec.variance_amount,
                    rec.monthly_planned_amount,
                ))

    # ─────────────────────────────────────────────
    # ORM Overrides
    # ─────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'cash.limit.release.plan'
                    ) or 'New'
                )
        return super().create(vals_list)

    # def unlink(self):
    #     if any(rec.state == 'approved' for rec in self):
    #         raise ValidationError(_(
    #             "Approved Cash Limit Release Plans cannot be deleted. "
    #             "Please cancel them first."
    #         ))
    #     return super().unlink()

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
    
    
    def action_view_monthly_cash_plan(self):
        self.ensure_one()
        if not self.monthly_cash_plan_id:
            return False
        return {
            'type':      'ir.actions.act_window',
            'name':      _('Monthly Cash Plan'),
            'res_model': 'monthly.cash.plan',
            'view_mode': 'form',
            'res_id':    self.monthly_cash_plan_id.id,
            'target':    'current',
        }