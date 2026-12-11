from odoo import api, fields, models, _
from lxml import etree
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
import json
import calendar


class AnnualCashPlanLine(models.Model):
    _name = 'annual.cash.plan.line'
    _description = 'Annual Cash Plan Line'
    _inherit = ['mail.thread']
    _order = 'sequence, id'


    plan_id = fields.Many2one(
        'annual.cash.plan',
        string='Cash Plan',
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
    sequence = fields.Integer(string='Sequence', default=10)


    account_id = fields.Many2one(
        'account.account',
        string='Account',
        domain="[('company_ids', 'in', [company_id])]",
        context={'show_parent_account': True},
    )

    planning_method = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
        ('commitment', 'Commitment-Based'),
        ('auto_populate', 'Commitment Based'),
    ], string='Planning Method', tracking=True)

    
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string='Ceiling Type',
        readonly=True,
        help='Ceiling type of the budget distribution line this line was '
             'fetched from (Tax, Non-Tax, ...). Splits the National Revenue '
             'Forecast by ceiling type.',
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

    # ─────────────────────────────────────────────
    # Segments 1–10 (shown/hidden/renamed via get_views)
    # ─────────────────────────────────────────────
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

    # ─────────────────────────────────────────────
    # Budget & Monthly Amounts
    # ─────────────────────────────────────────────
    approved_budget = fields.Monetary(string='Approved Budget', help='Total budget approved for this line for the financial year.',)

    month_01 = fields.Monetary(string='Month 1', tracking=True)
    month_02 = fields.Monetary(string='Month 2', tracking=True)
    month_03 = fields.Monetary(string='Month 3', tracking=True)
    month_04 = fields.Monetary(string='Month 4', tracking=True)
    month_05 = fields.Monetary(string='Month 5', tracking=True)
    month_06 = fields.Monetary(string='Month 6', tracking=True)
    month_07 = fields.Monetary(string='Month 7', tracking=True)
    month_08 = fields.Monetary(string='Month 8', tracking=True)
    month_09 = fields.Monetary(string='Month 9', tracking=True)
    month_10 = fields.Monetary(string='Month 10', tracking=True)
    month_11 = fields.Monetary(string='Month 11', tracking=True)
    month_12 = fields.Monetary(string='Month 12', tracking=True)




    # ─────────────────────────────────────────────
    # Dynamic Month Labels
    # ─────────────────────────────────────────────
    month_label_01 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_02 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_03 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_04 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_05 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_06 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_07 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_08 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_09 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_10 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_11 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_12 = fields.Char(compute='_compute_month_labels', store=False)

    # ─────────────────────────────────────────────
    # Total of all months
    # ─────────────────────────────────────────────
    total_months = fields.Monetary(
        string='Total',
        compute='_compute_total_months',
        store=True,
        help='The total amount planned across all 12 months.\n\n'
         'Calculation: Month 1 + Month 2 + ... + Month 12.',
    )

    # ─────────────────────────────────────────────
    # Quarter totals (fiscal-year quarters: months 1-3, 4-6, 7-9, 10-12)
    # ─────────────────────────────────────────────
    quarter_1_total = fields.Monetary(
        string='Q1 Total', compute='_compute_quarter_totals',
        help='Month 1 + Month 2 + Month 3 of the fiscal year.')
    quarter_2_total = fields.Monetary(
        string='Q2 Total', compute='_compute_quarter_totals',
        help='Month 4 + Month 5 + Month 6 of the fiscal year.')
    quarter_3_total = fields.Monetary(
        string='Q3 Total', compute='_compute_quarter_totals',
        help='Month 7 + Month 8 + Month 9 of the fiscal year.')
    quarter_4_total = fields.Monetary(
        string='Q4 Total', compute='_compute_quarter_totals',
        help='Month 10 + Month 11 + Month 12 of the fiscal year.')

    past_quarter_month_indices = fields.Char(
        compute='_compute_past_quarter_month_indices',
        store=False,
        help='Identifies the months that are already covered by a Monthly Cash Plan. '
    )

    budget_remaining = fields.Monetary(
        string='Remaining',
        compute='_compute_budget_remaining',
        store=True,
        help='The amount of the approved budget that has not yet been planned.\n\n'
         'Calculation: Approved Budget - Total of all monthly amounts.'
    )

    # ─────────────────────────────────────────────
    # Debt Servicing Fields
    # ─────────────────────────────────────────────
    debt_type = fields.Selection([
        ('domestic_bond',         'Government Bond'),
        ('domestic_tb',           'Treasury Bill'),
        ('domestic_bank_loan',    'Domestic Bank Loan'),
        ('external_bilateral',    'Bilateral'),
        ('external_multilateral', 'Multilateral'),
        ('external_commercial',   'Commercial'),
    ], string='Debt Type')

    payment_type = fields.Selection([
        ('principal', 'Principal Repayment'),
        ('interest',  'Interest Payment'),
        ('fee',       'Commitment Fee / Charges'),
    ], string='Payment Type')

    # Loan details — ready for DMFAS when integration lands
    loan_reference   = fields.Char(string='Loan Reference')
    creditor_name    = fields.Char(string='Creditor / Lender')
    loan_currency_id = fields.Many2one('res.currency', string='Loan Currency')
    exchange_rate    = fields.Float(string='Exchange Rate to KIP', digits=(12, 6), default=1.0)

    amount_in_kip = fields.Monetary(
        string='Total in KIP',
        compute='_compute_amount_in_kip',
        store=True,
        help='The total planned amount converted into KIP using the exchange rate.\n\n'
    )

    is_debt_plan = fields.Boolean(
        related='plan_id.is_debt_plan',
        store=True,
        readonly=True,
    )

    # shared logic — annual.cash.plan.line and monthly.cash.plan.line

    actual_budget = fields.Monetary(
        string='Actual Budget',
        compute='_compute_actual_budget',
        help="Sum of actual amounts paid (via reconciled payments) against "
            "this line's Account/Organisation, within the Fiscal Year. "
            "Based on payment/reconciliation date, not invoice date — a "
            "payment made this year against an older bill still counts.",
    )

    # ─────────────────────────────────────────────
    # Computes
    # ─────────────────────────────────────────────
    @api.depends('plan_id.fiscal_year_id')
    def _compute_month_labels(self):
        for rec in self:
            fy = rec.plan_id.fiscal_year_id
            if fy and fy.date_from:
                start = fy.date_from
                labels = []
                for i in range(12):
                    month_num = ((start.month - 1 + i) % 12) + 1
                    year_offset = (start.month - 1 + i) // 12
                    yr = start.year + year_offset
                    labels.append(
                        #f"{calendar.month_abbr[month_num]} {yr}"
                        f"{calendar.month_abbr[month_num]}"
                    )
            else:
                labels = [f"Month {i + 1}" for i in range(12)]

            for idx, label in enumerate(labels, 1):
                setattr(rec, f'month_label_{idx:02d}', label)

    
    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_account_chapter_id(self):
        # A stored *related* is recomputed at flush time in whatever environment
        # triggers the flush - the plain request env - so accounts that are only
        # readable with elevated rights / show_parent_account raised an
        # AccessError even when the lines themselves were created under sudo.
        for line in self:
            line.account_chapter_id = line.account_id.sudo().with_context(
                show_parent_account=True).account_chapter_id

    @api.depends('account_id', 'segment1', 'plan_id.fiscal_year_id', 'plan_id.plan_type')
    def _compute_actual_budget(self):
        MoveLine = self.env['account.move.line']
        PartialReconcile = self.env['account.partial.reconcile']

        for rec in self:
            fy = rec.plan_id.fiscal_year_id if rec.plan_id else False
            if not (fy and fy.date_from and fy.date_to and rec.account_id and rec.segment1):
                rec.actual_budget = 0.0
                continue

            move_type = 'out_invoice' if rec.plan_id.plan_type == 'revenue' else 'in_invoice'

            matching_lines = MoveLine.search([
                ('move_id.move_type', '=', move_type),
                ('parent_state', '=', 'posted'),
                ('move_id.segment1', '=', rec.segment1.id),
                '|',
                '&', ('real_account_id', '!=', False), ('real_account_id', '=', rec.account_id.id),
                '&', ('real_account_id', '=', False), ('account_id', '=', rec.account_id.id),
            ])

            if not matching_lines:
                rec.actual_budget = 0.0
                continue

            partials = PartialReconcile.search([
                '|',
                ('debit_move_id', 'in', matching_lines.ids),
                ('credit_move_id', 'in', matching_lines.ids),
            ])

            total_paid = 0.0
            for partial in partials:
                pay_date = partial.max_date
                if pay_date and fy.date_from <= pay_date <= fy.date_to:
                    total_paid += partial.amount

            rec.actual_budget = total_paid
    
    @api.depends(
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _compute_total_months(self):
        for rec in self:
            rec.total_months = sum(
                getattr(rec, f'month_{i:02d}') for i in range(1, 13)
            )
 
    @api.depends(
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _compute_quarter_totals(self):
        for rec in self:
            for q in range(1, 5):
                setattr(rec, f'quarter_{q}_total', sum(
                    getattr(rec, f'month_{i:02d}') for i in range(q * 3 - 2, q * 3 + 1)
                ))

    @api.depends(
        'approved_budget',
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _compute_budget_remaining(self):
        for rec in self:
            total = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))
            rec.budget_remaining = rec.approved_budget - total

    @api.depends('total_months', 'exchange_rate')
    def _compute_amount_in_kip(self):
        for rec in self:
            rate = rec.exchange_rate or 1.0
            rec.amount_in_kip = rec.total_months * rate
    
    
    @api.constrains(
        'approved_budget',
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _check_total_months_vs_budget(self):
        """
        Prevent saving when the sum of monthly amounts exceeds the approved
        budget. Applies to ALL planning methods — manual entry, equal
        distribution, and trend-based — since months are user-editable
        after any distribution, not just under manual mode.

        Uses currency-precision tolerance so legitimate float rounding
        from equal distribution (e.g. budget / 5 months) doesn't trip a
        false positive.
        """
        if self.env.context.get('skip_budget_total_check'):
            # Locked months restored from Monthly Cash Plans that already
            # planned more than the budget: reality, reported in the chatter.
            return
        for rec in self:
            if not rec.approved_budget:
                continue
            total = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))
            currency = rec.currency_id or rec.company_id.currency_id
            if float_compare(total, rec.approved_budget,
                            precision_rounding=currency.rounding) > 0:
                raise ValidationError(_(
                    "Line '%(account)s': the sum of monthly amounts (%(total)s) "
                    "exceeds the Approved Budget (%(budget)s). "
                    "Please reduce the monthly values so they do not exceed "
                    "the approved budget."
                ) % {
                    'account': rec.account_id.display_name or _('(no account)'),
                    'total':   '%.2f' % total,
                    'budget':  '%.2f' % rec.approved_budget,
                })

    @api.constrains(
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _check_no_negative_months(self):
        """No period of an Annual Cash Plan may be negative (FPDD:
        "Validate no negative amounts for any period")."""
        for rec in self:
            fy = rec.plan_id.fiscal_year_id
            negative = []
            for i in range(1, 13):
                amount = rec[f'month_{i:02d}']
                if amount < 0:
                    if fy and fy.date_from:
                        label = calendar.month_name[((fy.date_from.month - 1 + i - 1) % 12) + 1]
                    else:
                        label = _('Month %s') % i
                    negative.append('%s (%.2f)' % (label, amount))
            if negative:
                raise ValidationError(_(
                    "Line '%(account)s': amounts cannot be negative for any "
                    "period. Negative: %(months)s."
                ) % {
                    'account': rec.account_id.display_name or _('(no account)'),
                    'months': ', '.join(negative),
                })

    @api.onchange(
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _onchange_warn_total_exceeds_budget(self):
        """
        Immediate UI warning when the running total exceeds approved budget,
        regardless of planning method (values are editable post-distribution
        too). Tolerance matches the server-side constraint.
        """
        if not self.approved_budget:
            return
        total = sum(getattr(self, f'month_{i:02d}') for i in range(1, 13))
        currency = self.currency_id or self.company_id.currency_id
        if float_compare(total, self.approved_budget,
                        precision_rounding=currency.rounding) > 0:
            return {
                'warning': {
                    'title': _('Budget Exceeded'),
                    'message': _(
                        "The sum of monthly amounts (%(total)s) exceeds "
                        "the Approved Budget (%(budget)s) by %(diff)s.\n\n"
                        "You will not be able to save until this is corrected."
                    ) % {
                        'total':  '%.2f' % total,
                        'budget': '%.2f' % self.approved_budget,
                        'diff':   '%.2f' % (total - self.approved_budget),
                    },
                }
            }

    
    
    
    @api.depends('plan_id.fiscal_year_id', 'plan_id.locked_month_count')
    def _compute_past_quarter_month_indices(self):
        """
        Returns a JSON list of month_XX indices (1-based) that already have
        a committed Monthly Cash Plan (via plan_id.locked_month_count),
        so the view can mark them readonly. Driven by actual MCP existence,
        not calendar quarter — correct across annual plan revisions.
        """
        for rec in self:
            locked = rec.plan_id.locked_month_count if rec.plan_id else 0
            rec.past_quarter_month_indices = json.dumps(list(range(1, locked + 1)))
    
    
    def _default_segment1(self):
        """Pick up segment1 from the plan when lines are created inline."""
        plan_id = self.env.context.get('default_plan_id')
        if plan_id:
            plan = self.env['annual.cash.plan'].browse(plan_id)
            return plan.segment1
        return False

    @api.constrains('account_id', 'plan_id')
    def _check_account_in_budget_distribution(self):
        """A line can only use a budget head (account) of the Budget
        Distribution of the plan's spending unit."""
        allowed_by_plan = {}
        for line in self.filtered('account_id'):
            plan = line.plan_id
            if plan not in allowed_by_plan:
                allowed_by_plan[plan] = plan._budget_distribution_account_ids()
            plan._raise_if_not_budget_head(line.account_id, allowed_by_plan[plan])

    def _default_planning_method(self, plan=None, account=None):
        """The Planning Method a line gets: the plan's own on a Public Debt
        plan, otherwise the account's (account, parents, Sub Group, Group,
        then the plan's Organisation), as Fetch from Budget sets it."""
        plan = plan or self.plan_id
        account = account or self.account_id
        if not plan:
            return False
        if plan.is_debt_plan:
            return plan.planning_method
        if not account or plan.plan_type not in ('expenditure', 'revenue'):
            return False
        return account.sudo().with_context(show_parent_account=True)._get_effective_acp_planning(
            plan.plan_type, plan.segment1)[0]

    @api.onchange('account_id')
    def _onchange_account_id_planning_method(self):
        """A line added by hand takes its account's Planning Method, which
        decides whether its months can be typed (Manual only)."""
        if self.account_id and self.plan_id:
            self.planning_method = self._default_planning_method()

    @api.model_create_multi
    def create(self, vals_list):
        Plan = self.env['annual.cash.plan']
        Account = self.env['account.account']
        for vals in vals_list:
            if vals.get('planning_method') or not vals.get('plan_id') or not vals.get('account_id'):
                continue
            vals['planning_method'] = self._default_planning_method(
                Plan.browse(vals['plan_id']), Account.browse(vals['account_id']))
        return super().create(vals_list)

    @api.onchange('plan_id')
    def _onchange_plan_id_segment1(self):
        """Keep segment1 in sync when plan_id is set/changed."""
        if self.plan_id and self.plan_id.segment1:
            self.segment1 = self.plan_id.segment1
        
    


    @api.model

    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        ctx_tier = self.env.context.get('default_tier') or ''

        # ── Resolve locked month count ONCE, before any view loop ────────────
        active_id = (self.env.context.get('active_id') or
                     self.env.context.get('default_plan_id'))
        locked_count = 0
        if active_id:
            annual_plan = self.env['annual.cash.plan'].browse(active_id)
            if annual_plan.exists():
                locked_count = annual_plan._get_locked_month_count()

        past_indices = list(range(1, locked_count + 1))

        # ── Process each view type once ───────────────────────────────────────────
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

            # ── Segment field visibility, labels, domains ─────────────────────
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

            # ── Committed months → readonly ───────────────────────────────
            for idx in past_indices:
                for node in arch.xpath(f'//field[@name="month_{idx:02d}"]'):
                    node.set('readonly', '1')

            # ── Lock identity fields once ANY month is committed ───────────
            if locked_count > 0:
                for fname in ['approved_budget', 'account_id'] + [f'segment{i}' for i in range(1, 11)]:
                    for node in arch.xpath(f'//field[@name="{fname}"]'):
                        node.set('readonly', '1')

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
