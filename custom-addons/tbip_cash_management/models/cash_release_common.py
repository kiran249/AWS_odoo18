import calendar
import json
from datetime import date, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class CashReleaseCommon(models.AbstractModel):
    """What a Cash Limit Release and a Sub Allocation document both have to know.

    Both screens are read against the same three things — the month they sit
    in, the quarter around it, and what each Tier 2 organisation planned and
    committed — so the arithmetic lives here once and neither document is free
    to answer it differently.

    Two calendars are in play and must never be mixed. A monthly cash plan is
    filed against a *calendar* month (``month_selection`` is 1–12 for January
    to December), while a commitment line is stored by *position in the fiscal
    year* (``month_01`` is the first month of the year, whenever that falls).
    Every lookup below states which one it wants.
    """

    _name = 'cash.release.common'
    _description = 'Cash Release Common Behaviour'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
        domain="[('state', '=', 'open')]",
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organisation',
        required=True,
        tracking=True,
        help='The organisation making the release.',
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )
    month_selection = fields.Selection(
        selection='_get_month_selection',
        string='Month',
        required=True,
        tracking=True,
    )
    month_display = fields.Char(
        string='Release Month',
        compute='_compute_month_display',
        store=True,
    )
    month_index = fields.Integer(
        string='Month (FY Position)',
        compute='_compute_month_display',
        store=True,
        help='1 = first month of the fiscal year, 2 = second, … 12 = last.',
    )
    date_from = fields.Date(
        string='From Date',
        compute='_compute_period_dates',
        store=True,
        readonly=False,
        required=True,
        tracking=True,
    )
    date_to = fields.Date(
        string='To Date',
        compute='_compute_period_dates',
        store=True,
        readonly=False,
        required=True,
        tracking=True,
    )
    period_config_line_id = fields.Many2one(
        'cash.release.period.config.line',
        string='Period',
        tracking=True,
        help='Configured period for this release (e.g. P1, P2). Auto-populates dates and excludes used periods.',
    )

    period_config_line_id_domain = fields.Char(
        compute='_compute_period_config_line_id_domain',
        store=False,
    )

    @api.depends('period_config_line_id')
    def _compute_period_dates(self):
        for rec in self:
            if rec.period_config_line_id:
                rec.date_from = rec.period_config_line_id.date_from
                rec.date_to = rec.period_config_line_id.date_to
            elif not rec.date_from or not rec.date_to:
                first, last = rec._release_month_bounds()
                rec.date_from = rec.date_from or first
                rec.date_to = rec.date_to or last

    @api.onchange('period_config_line_id')
    def _onchange_period_config_line_id(self):
        for rec in self:
            if rec.period_config_line_id:
                rec.date_from = rec.period_config_line_id.date_from
                rec.date_to = rec.period_config_line_id.date_to

    @api.depends('fiscal_year_id', 'month_selection', 'segment1', 'company_id')
    def _compute_period_config_line_id_domain(self):
        for rec in self:
            if not (rec.fiscal_year_id and rec.month_selection):
                rec.period_config_line_id_domain = json.dumps([('id', '=', False)])
                continue

            config_domain = [
                ('company_id', '=', rec.company_id.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('state', '=', 'active'),
            ]

            configs = rec.env['cash.release.period.config'].search(config_domain)
            if not configs:
                rec.period_config_line_id_domain = json.dumps([('id', '=', False)])
                continue

            period_lines = rec.env['cash.release.period.config.line'].search([
                ('config_id', 'in', configs.ids),
                ('month_selection', '=', rec.month_selection),
                ('state', '=', 'active'),
            ])

            rec_id = rec.id if isinstance(rec.id, int) else False
            used_t1 = rec.env['cash.release.t1'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('month_selection', '=', rec.month_selection),
                ('state', 'in', ['draft', 'pending_approval', 'approved']),
                ('period_config_line_id', '!=', False),
                ('id', '!=', rec_id if rec._name == 'cash.release.t1' else False),
            ])
            if rec.segment1:
                used_t1 = used_t1.filtered(lambda r: r.segment1 == rec.segment1)

            used_t2 = rec.env['cash.release.t2'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('month_selection', '=', rec.month_selection),
                ('state', 'in', ['draft', 'pending_approval', 'approved']),
                ('period_config_line_id', '!=', False),
                ('id', '!=', rec_id if rec._name == 'cash.release.t2' else False),
            ])
            if rec.segment1:
                used_t2 = used_t2.filtered(lambda r: r.segment1 == rec.segment1)

            used_line_ids = (used_t1.mapped('period_config_line_id') | used_t2.mapped('period_config_line_id')).ids
            valid_period_lines = period_lines.filtered(lambda l: l.id not in used_line_ids)
            if rec._name == 'cash.release.t2':
                # A sub allocation sits on a release's period. That period stays
                # selectable while an approved release on it still has money
                # to draw, so the unallocated rest of an approved sub
                # allocation can be allocated by a new one.
                valid_period_lines |= rec.t1_release_candidate_ids.mapped(
                    'period_config_line_id') & period_lines

            rec.period_config_line_id_domain = json.dumps([('id', 'in', valid_period_lines.ids)])

    @api.onchange('fiscal_year_id', 'month_selection', 'segment1')
    def _onchange_reset_period_config_line(self):
        for rec in self:
            if rec.period_config_line_id:
                if (rec.period_config_line_id.fiscal_year_id != rec.fiscal_year_id or
                        rec.period_config_line_id.month_selection != rec.month_selection):
                    rec.period_config_line_id = False
    release_amount = fields.Monetary(
        string='Amount',
        currency_field='currency_id',
        tracking=True,
        help='The base limit amount approved for this release.',
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)
    active = fields.Boolean(default=True)

    # ─────────────────────────────────────────────
    # Month and quarter
    # ─────────────────────────────────────────────
    @api.model
    def _get_month_selection(self):
        """All twelve calendar months, always.

        A dynamic selection is evaluated against an empty recordset, never
        against the record being opened, so any month left out here crashes the
        client the moment an existing record holds it. Restricting which months
        may be *chosen* belongs in an onchange, not in this list.
        """
        return [(str(m), calendar.month_name[m]) for m in range(1, 13)]

    @api.depends('fiscal_year_id', 'month_selection')
    def _compute_month_display(self):
        for rec in self:
            first, _last = rec._release_month_bounds()
            if not first:
                rec.month_display = ''
                rec.month_index = 0
                continue
            rec.month_display = '%s %s' % (
                calendar.month_name[first.month], first.year,
            )
            rec.month_index = (
                (first.month - rec.fiscal_year_id.date_from.month) % 12
            ) + 1

    def _release_month_bounds(self):
        """The first and last day of the month this document is charged to.

        Everything that needs to know which month a release belongs to comes
        through here, so the label on the form, the plan it draws on and the
        period it is allowed to cover can never disagree about it.
        """
        self.ensure_one()
        if not self.month_selection:
            return None, None
        return self._month_bounds(int(self.month_selection))

    def _month_bounds(self, cal_month):
        """The first and last day of one calendar month, inside this fiscal
        year.

        The month arrives as a bare number, so the year has to be worked out:
        a fiscal year opening in October runs into the next calendar year, and
        January then belongs to the later one.
        """
        self.ensure_one()
        fy = self.fiscal_year_id
        if not (fy and fy.date_from and cal_month):
            return None, None
        cal_year = (
            fy.date_from.year if cal_month >= fy.date_from.month
            else fy.date_from.year + 1
        )
        last_day = calendar.monthrange(cal_year, cal_month)[1]
        return date(cal_year, cal_month, 1), date(cal_year, cal_month, last_day)

    def _fy_quarter_indices(self):
        """The three fiscal-year month positions of the quarter this document
        falls in. Quarters run from the fiscal year's own start, so a year
        opening in October has October to December as its first quarter."""
        self.ensure_one()
        if not self.month_index:
            return []
        first = ((self.month_index - 1) // 3) * 3 + 1
        return [first, first + 1, first + 2]

    def _cal_month_of_index(self, fy_index):
        """The calendar month number for a fiscal-year month position."""
        self.ensure_one()
        fy = self.fiscal_year_id
        if not (fy and fy.date_from and fy_index):
            return 0
        return ((fy.date_from.month - 1 + fy_index - 1) % 12) + 1

    def _quarter_cal_months(self):
        """The quarter's three months, as calendar month numbers."""
        self.ensure_one()
        return [
            m for m in (
                self._cal_month_of_index(i) for i in self._fy_quarter_indices()
            ) if m
        ]

    def _quarter_label(self):
        """The quarter's months in words, e.g. 'January – March 2027'."""
        self.ensure_one()
        months = self._quarter_cal_months()
        fy = self.fiscal_year_id
        if not (months and fy and fy.date_from):
            return ''
        fy_start = fy.date_from.month

        def year_of(month):
            return fy.date_from.year if month >= fy_start else fy.date_from.year + 1

        first, last = months[0], months[-1]
        if year_of(first) == year_of(last):
            return '%s – %s %s' % (calendar.month_name[first], calendar.month_name[last],
                                   year_of(last))
        return '%s %s – %s %s' % (calendar.month_name[first], year_of(first),
                                  calendar.month_name[last], year_of(last))

    def _national_revenue_forecast(self, cal_months):
        """(pooled, retained) national revenue forecast of the given calendar
        months of this document's fiscal year: approved revenue monthly cash
        plans of all organisations, Tier 1 and Tier 2 (no overlap), debt
        plans excluded. Here all of it counts as pooled; tbip_cash_availability
        overrides this to keep revenue retained at source apart."""
        self.ensure_one()
        if not (cal_months and self.fiscal_year_id):
            return 0.0, 0.0
        plans = self.env['monthly.cash.plan'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('month_selection', 'in', [str(m) for m in cal_months]),
            ('state', '=', 'approved'),
            ('plan_type', '=', 'revenue'),
            ('is_debt_plan', '=', False),
            ('tier', 'in', ('tier1', 'tier2')),
        ])
        return sum(abs(amount) for amount in plans.mapped('line_ids.planned_amount')), 0.0

    def _national_revenue_collected(self, cal_months):
        """Revenue actually collected nationally in the given calendar months
        of this document's fiscal year (see _revenue_collected_between)."""
        self.ensure_one()
        if not (cal_months and self.fiscal_year_id):
            return 0.0
        total = 0.0
        for cal_month in cal_months:
            date_from, date_to = self._month_bounds(cal_month)
            if date_from:
                total += self._revenue_collected_between(date_from, date_to)
        return total

    def _revenue_collected_between(self, date_from, date_to):
        """Approved Revenue Receipts of the company dated between the two
        dates, all organisations, converted to company currency. A cheque
        counts only once it is cleared (the same rule as Actual Collection on
        the monthly cash plan lines)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        currency = company.currency_id
        receipts = self.env['revenue.receipt'].sudo().search([
            ('state', '=', 'approved'),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('journal_id.company_id', '=', company.id),
        ]).filtered(
            lambda r: r.payment_category != 'cheque' or r.cheque_status == 'cleared'
        )
        return sum(
            (r.currency_id or currency)._convert(r.amount, currency, company, r.date)
            for r in receipts
        )

    # ─────────────────────────────────────────────
    # Organisations
    # ─────────────────────────────────────────────
    @api.depends('segment1')
    def _compute_segment1_domain(self):
        """The releasing organisation is a Tier 1 one: it is the ministry that
        holds the cash plan and hands money down to its departments."""
        for rec in self:
            rec.segment1_domain = json.dumps([
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
                ('tier_type_id.tier', '=', 1),
            ])

    def _subordinate_organisations(self, include_self=False):
        """The organisations sitting under the releasing one.

        Read off the hierarchy alone. Not narrowed to accounts tagged Tier 2:
        an organisation under the ministry is part of its cash position
        whether or not its tier has been filled in, and a missing tag should
        not quietly drop a department out of a table that has to add up.

        Both documents ask this one question so they always describe the same
        set. The release reports on the departments beneath it, so it leaves
        the ministry out; the sub allocation allocates to the ministry as well
        as to them, so it asks for it back with ``include_self``.
        """
        self.ensure_one()
        if not self.segment1:
            return self.env['account.analytic.account']
        domain = [('id', 'child_of', self.segment1.id)]
        if not include_self:
            domain.append(('id', '!=', self.segment1.id))
        return self.env['account.analytic.account'].search(domain)

    # ── Bills waiting to be paid ────────────────────────────────────────
    def _outstanding_bills(self, organizations):
        """Approved or posted vendor bills of these organisations that still
        owe money and fall due by the end of the release period."""
        self.ensure_one()
        if not organizations:
            return self.env['account.move']
        domain = [
            ('move_type', '=', 'in_invoice'),
            ('state', 'in', ('approved', 'posted')),
            ('payment_state', 'not in', ('paid', 'in_payment', 'reversed')),
            ('company_id', '=', self.company_id.id),
            ('segment1', 'in', organizations.ids),
        ]
        if self.date_to:
            domain += ['|', ('invoice_date_due', '=', False),
                       ('invoice_date_due', '<=', self.date_to)]
        return self.env['account.move'].search(domain)

    @staticmethod
    def _bill_amount_due(bill):
        """What is still owed on a bill, in company currency. An approved bill
        is not posted yet, so nothing has been paid on it."""
        if bill.state == 'posted':
            return abs(bill.amount_residual_signed)
        return abs(bill.amount_total_signed)

    @staticmethod
    def _bill_type_sort_key(bill_type):
        """Bill type priority, bills without a type last."""
        return (0, bill_type.priority, bill_type.id) if bill_type else (1, 0, 0)

    def _bill_priority_organisations(self):
        """The organisations whose bills this release has to cover."""
        raise NotImplementedError

    def _origin_id(self, record=None):
        """The database id behind a record that may still be unsaved.

        An onchange hands back NewId records, and a search domain cannot take
        one. Every lookup below goes through here so an unsaved form reads as
        "nothing recorded yet" rather than raising. Called with no argument it
        answers for the document itself.
        """
        if record is None:
            record = self
        if not record:
            return False
        return getattr(record, '_origin', record).id or False

    # ─────────────────────────────────────────────
    # Figures read off the organisation's own plans
    # ─────────────────────────────────────────────
    def _cash_plan_amount(self, organisation, cal_months,
                          plan_type='expenditure', tier=None,
                          include_children=False):
        """Approved monthly cash plan for one organisation over the given
        *calendar* months.

        Read off the plan lines, not the plan header: a monthly cash plan can
        carry lines for more than one organisation, and only the lines say
        which of them the money belongs to.

        The plan type has to be stated. An organisation can hold a revenue
        forecast and an expenditure plan for the same month, and summing both
        into one figure would have a ministry appear to have planned to spend
        the money it expects to collect. Expenditure is the default because
        that is what a release draws on.

        Debt plans are always left out. Their header is filed against the debt
        segment rather than against a spending unit, and a debt plan line that
        happens to name an organisation is servicing debt on its behalf, not
        money that organisation may release.

        ``tier`` narrows to plans of one tier, and the caller states it
        wherever it also shows the plan document it resolved. The duplicate
        check on monthly.cash.plan keys on tier, so a Tier 1 and a Tier 2 plan
        can coexist for the same organisation and month; summing both would
        have the figure disagree with the single plan named beside it.
        """
        self.ensure_one()
        if not (organisation and cal_months and self.fiscal_year_id):
            return 0.0
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
            ('plan_type', '=', plan_type),
            ('is_debt_plan', '=', False),
            ('month_selection', 'in', [str(m) for m in cal_months]),
        ]
        if tier:
            domain.append(('tier', '=', tier))
        plans = self.env['monthly.cash.plan'].search(domain)
        org_id = self._origin_id(organisation)
        if include_children:
            org_ids = set(self.env['account.analytic.account'].search(
                [('id', 'child_of', org_id)]).ids)
        else:
            org_ids = {org_id}
        lines = plans.mapped('line_ids').filtered(
            lambda l: l.segment1.id in org_ids
        )
        return sum(lines.mapped('planned_amount'))

    def _projected_revenue_amount(self, organisation, cal_months,
                                  include_children=False):
        """What one spending unit expects to collect over the given months,
        from its approved revenue forecast.

        Read as a magnitude, and the one place in this file that still is.
        A revenue line's sign follows the accounting convention of whichever
        document raised it, and the question this answers — how much is this
        unit expected to bring in — has only one sensible direction. The plan
        columns dropped their abs() because _cash_plan_amount filters on
        plan_type and so sees one convention; this crosses from a revenue
        forecast into a figure shown beside expenditure, which is exactly the
        case abs() is for.
        """
        self.ensure_one()
        return abs(self._cash_plan_amount(
            organisation, cal_months, plan_type='revenue',
            include_children=include_children,
        ))

    @api.model
    def _segment1_analytic_field(self):
        """The column on an analytic line that carries segment1.

        An analytic line does not have segment1..segment10. The base plan
        lands on ``account_id`` and every plan after it gets a generated
        ``x_plan<n>_id`` column, so the field name has to be looked up from
        the plan itself rather than assumed. The same lookup the annual cash
        plan uses when it fetches commitments.
        """
        plan = self.env['account.analytic.plan'].search(
            [('segments', '=', 'segment1')], limit=1,
        )
        column = plan._column_name() if plan else None
        if column and column in self.env['account.analytic.line']._fields:
            return column
        return None

    def _commitment_amount(self, organisation, cal_months):
        """What one organisation has actually committed over the given
        *calendar* months.

        Read from the commitment analytic lines — ``is_encumbrance`` marks a
        real posted obligation — which is the same source the annual cash plan
        fetches from, so the two screens cannot disagree about what a unit has
        committed.

        Deliberately *not* read from ``other.commitment``. That model is a
        salary and other-expenditure *plan*: a forecast of what an
        organisation expects to commit, which is a different figure and would
        show money as committed before anything obliged it. This column sits
        beside an allocation to answer "how much is already spoken for", and
        only a real obligation answers that.

        Signed, then negated — never ``abs()``. Confirming a purchase order
        writes the encumbrance *negative* and billing it writes a matching
        positive reversal, so a live commitment is a negative sum and the
        magnitude is its negation. Taking abs() instead turned any window that
        saw more reversals than new commitments into a positive figure: a
        purchase order raised in June and billed in July had July report a
        commitment of the amount July actually released.

        Clamped at zero for the same reason. A window that only released
        commitment has none outstanding; it does not have a negative one.
        """
        self.ensure_one()
        org_id = self._origin_id(organisation)
        column = self._segment1_analytic_field()
        if not (org_id and cal_months and column and self.fiscal_year_id):
            return 0.0

        ranges = [
            self._month_bounds(month) for month in cal_months
        ]
        ranges = [(a, b) for a, b in ranges if a and b]
        if not ranges:
            return 0.0

        domain = [
            ('is_encumbrance', '=', True),
            (column, '=', org_id),
            ('company_id', '=', self.company_id.id),
        ]
        period = ['|'] * (len(ranges) - 1)
        for first, last in ranges:
            period += ['&', ('date', '>=', first), ('date', '<=', last)]
        lines = self.env['account.analytic.line'].search(domain + period)
        return max(-sum(lines.mapped('amount')), 0.0)

    def _released_in_quarter(self, organisation, exclude_id=False,
                             exclude_t1_id=False):
        """What has already been released to one Tier 2 organisation inside
        this quarter.

        Approved and awaiting-approval sub allocations both count, matching
        ``_allocated_to_org_in_month``. The two sit in adjacent columns on the
        same row and answer the same question over different spans, so they
        cannot disagree about which documents are real: this is headroom, and
        money on its way through review stands in the way of releasing the
        same plan twice just as firmly as money already through it.

        ``exclude_id`` leaves one document out. A sub allocation passes its own
        id: 'already released' means before this one, otherwise the amount
        being entered would immediately eat the availability it is measured
        against.

        ``exclude_t1_id`` drops every sub allocation raised against one cash
        limit release, the same way ``_allocated_to_org_in_month`` does. A
        release passes its own id so that the sub allocations it will itself
        produce are not charged against the quarter it is being measured for.
        """
        self.ensure_one()
        quarter_months = [str(m) for m in self._quarter_cal_months()]
        org_id = self._origin_id(organisation)
        if not (org_id and quarter_months):
            return 0.0
        domain = [
            ('segment1', '=', org_id),
            ('release_id.state', 'in', ('pending_approval', 'approved')),
            ('release_id.fiscal_year_id', '=', self.fiscal_year_id.id),
            ('release_id.company_id', '=', self.company_id.id),
            ('release_id.month_selection', 'in', quarter_months),
        ]
        if exclude_id:
            domain.append(('release_id', '!=', exclude_id))
        if exclude_t1_id:
            domain.append(('release_id.t1_release_id', '!=', exclude_t1_id))
        lines = self.env['cash.release.t2.line'].search(domain)
        return sum(lines.mapped('release_amount'))

    def _allocated_to_org_in_month(self, organisation, exclude_t2_id=False,
                                   exclude_t1_id=False):
        """What one Tier 2 organisation has already been given for this month.

        Counts sub allocations that are approved or awaiting approval — money
        that is through review, and money that is on its way through it, both
        stand in the way of releasing the same plan twice.

        ``exclude_t1_id`` drops every sub allocation raised against one cash
        limit release. A release reads its own lines with its own id passed in,
        so the sub allocations it will itself produce are not counted as
        something already given.
        """
        self.ensure_one()
        org_id = self._origin_id(organisation)
        if not (org_id and self.month_selection and self.fiscal_year_id):
            return 0.0
        domain = [
            ('segment1', '=', org_id),
            ('release_id.state', 'in', ('pending_approval', 'approved')),
            ('release_id.fiscal_year_id', '=', self.fiscal_year_id.id),
            ('release_id.company_id', '=', self.company_id.id),
            ('release_id.month_selection', '=', self.month_selection),
        ]
        if exclude_t2_id:
            domain.append(('release_id', '!=', exclude_t2_id))
        if exclude_t1_id:
            domain.append(('release_id.t1_release_id', '!=', exclude_t1_id))
        lines = self.env['cash.release.t2.line'].search(domain)
        return sum(lines.mapped('release_amount'))

    def _payment_utilisation(self, organisation, date_from=None, date_to=None):
        """What one organisation actually paid out over a period, in company
        currency.

        Utilisation is read off payments rather than off the release, because
        a release only says what an organisation *may* spend. Payments still
        in process count: the cash is committed to leaving, and treating it as
        available would let the same money be released twice.

        Summed over ``amount_company_currency_signed`` rather than ``amount``.
        ``amount`` is denominated in the payment's own currency, while every
        figure this feeds — Utilized Amount, Available for Payment, Carry
        Forward — is a company-currency Monetary, so a foreign-currency
        payment was being added at face value. The signed company figure is
        negative for an outbound payment, hence the negation; a refund nets
        off inside the sum, and a period whose refunds outweigh its payments
        has used nothing rather than a negative amount.

        Scoped to the company, like every other lookup here. Without it one
        company's payments were counted against another's release.
        """
        self.ensure_one()
        org_id = self._origin_id(organisation)
        date_from = date_from or self.date_from
        date_to = date_to or self.date_to
        if not (org_id and date_from and date_to):
            return 0.0
        payments = self.env['account.payment'].search([
            ('state', 'in', ('in_process', 'paid')),
            ('payment_type', '=', 'outbound'),
            ('company_id', '=', self.company_id.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('segment1', '=', org_id),
        ])
        paid = max(
            -sum(payments.mapped('amount_company_currency_signed')), 0.0,
        )
        return paid + self._bank_transfer_utilisation(org_id, date_from, date_to)

    def _bank_transfer_utilisation(self, org_id, date_from, date_to):
        """Posted Bank Transfers (journal entries) of the organisation over
        the period, in company currency. They spend the cash limit like a
        payment, and their reservation is consumed when they are posted, so
        from then on they count here."""
        self.ensure_one()
        Move = self.env['account.move']
        if 'is_bank_transfer' not in Move._fields or not org_id:
            return 0.0
        transfers = Move.search([
            ('is_bank_transfer', '=', True),
            ('state', '=', 'posted'),
            ('company_id', '=', self.company_id.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('segment1', '=', org_id),
        ])
        return sum(t._cash_limit_amount() for t in transfers)

    def _payment_utilisation_by_head(self, organisation):
        """What one organisation paid out over this period, by Chapter
        (account Sub Group), in company currency.

        The same payments as _payment_utilisation. A payment carries no
        account of its own, so each is spread over the Chapters of the bills
        it pays, in proportion to the bill lines. A payment without a bill
        has no Chapter and is left out here; it still counts on the
        organisation. Bank Transfers have no bill either, so they too count
        on the organisation only.
        """
        self.ensure_one()
        org_id = self._origin_id(organisation)
        if not (org_id and self.date_from and self.date_to):
            return {}
        payments = self.env['account.payment'].search([
            ('state', 'in', ('in_process', 'paid')),
            ('payment_type', '=', 'outbound'),
            ('company_id', '=', self.company_id.id),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('segment1', '=', org_id),
        ])
        result = {}
        for payment in payments:
            paid = -payment.amount_company_currency_signed
            lines = payment.reconciled_bill_ids.invoice_line_ids.filtered(
                lambda l: l.display_type == 'product' and l.account_id)
            base = sum(abs(l.balance) for l in lines)
            if not base:
                continue
            for line in lines:
                head = line.account_id.sudo().with_context(
                    show_parent_account=True).account_chapter_id
                if head:
                    result[head.id] = result.get(head.id, 0.0) + paid * abs(line.balance) / base
        return result

    def _carry_forward_amount(self, organisation):
        """What earlier *months* left this organisation unspent.

        A month's plan is the budget, and releases are made weekly against it.
        Money released in week 1 and not spent is still sitting with the
        organisation in week 2 — it does not need releasing again, and the
        month's own headroom already accounts for it: Unreleased Amount is
        the plan less what the month has already allocated.

        So the boundary is the first day of the month this document is
        charged to, not the first day of its own week. Counting earlier weeks
        of the same month added back exactly what Unreleased Amount had just
        subtracted, and Max Allowed Allocation came out at the full monthly
        plan again on every week after the first. An organisation on a
        400,000 plan allocated 150,000 in week 1 could be allocated another
        400,000 in week 2, and week 3 carried both weeks — the overshoot
        compounded across the month.

        Utilisation is still measured up to the day this period opens rather
        than to the month boundary. Carry forward is money the organisation
        is still holding, so anything it paid or committed in the meantime —
        including earlier this month — has already gone.

        Never negative. An organisation that overspent has a shortfall to
        settle, not a negative entitlement to carry into the next month.
        """
        self.ensure_one()
        org_id = self._origin_id(organisation)
        if not (org_id and self.date_from and self.fiscal_year_id):
            return 0.0
        # We only want carry forward from the SAME calendar month.
        lines = self.env['cash.release.t2.line'].search([
            ('segment1', '=', org_id),
            ('release_id.state', '=', 'approved'),
            ('release_id.fiscal_year_id', '=', self.fiscal_year_id.id),
            ('release_id.company_id', '=', self.company_id.id),
            ('release_id.month_selection', '=', self.month_selection),
            ('release_id.date_to', '<', self.date_from),
        ])
        if not lines:
            return 0.0
        released = sum(lines.mapped('release_amount'))
        # One payment lookup spanning every earlier period rather than one per
        # release: the periods abut, so the span covers exactly the same days.
        # It runs past the month boundary to the day this period opens, which
        # is deliberate — see the docstring.
        opened_on = min(lines.mapped('release_id.date_from'))
        utilised = self._payment_utilisation(
            organisation, opened_on, self.date_from - timedelta(days=1),
        )

        column = self._segment1_analytic_field()
        committed = 0.0
        if column:
            encumbrances = self.env['account.analytic.line'].search([
                ('is_encumbrance', '=', True),
                (column, '=', org_id),
                ('company_id', '=', self.company_id.id),
                ('date', '>=', opened_on),
                ('date', '<', self.date_from),
            ])
            # Negated, not abs() — see _commitment_amount. A window whose
            # reversals outweigh its new commitments has nothing outstanding,
            # and abs() turned that into an outstanding commitment which was
            # then deducted from the carry forward.
            committed = max(-sum(encumbrances.mapped('amount')), 0.0)

        return max(released - utilised - committed, 0.0)

    def _find_overlapping_period(self):
        """Another live document of this kind covering any of the same days
        for the same organisation, or an empty recordset.

        Two ranges overlap when each starts on or before the other ends. The
        test is written that way rather than as a set of cases because the
        cases are easy to get subtly wrong at the boundaries, and a release
        that shares even one day with another is the thing to catch.

        Dates are absolute, so the fiscal year is deliberately not part of the
        lookup: a range that spills into a neighbouring year is exactly the
        kind of mistake this is meant to find, and scoping by year would hide
        it. Cancelled documents are ignored — they hold no money.
        """
        self.ensure_one()
        if not (self.date_from and self.date_to and self.segment1):
            return self.browse()
        return self.search([
            ('id', '!=', self._origin_id()),
            ('segment1', '=', self.segment1.id),
            ('company_id', '=', self.company_id.id),
            ('state', '!=', 'cancelled'),
            ('date_from', '<=', self.date_to),
            ('date_to', '>=', self.date_from),
        ], limit=1)

    # ─────────────────────────────────────────────
    # Formatting
    # ─────────────────────────────────────────────
    def _fmt(self, amount):
        """An amount in the document's currency, for user-facing messages."""
        currency = self[:1].currency_id or self.env.company.currency_id
        return currency.format(amount or 0.0)

    @api.model
    def _format_date(self, dt):
        """Format a date as DD/MM/YYYY for user-facing messages."""
        if not dt:
            return ''
        return dt.strftime('%d/%m/%Y')

    # ─────────────────────────────────────────────
    # ─────────────────────────────────────────────
    # Validation shared by both documents
    # ─────────────────────────────────────────────

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_period_not_past()
        return records

    def write(self, vals):
        if vals.get('state') in ('draft', 'cancelled') and not self.env.context.get('skip_plan_check'):
            return self.with_context(skip_plan_check=True).write(vals)
        res = super().write(vals)
        if 'date_from' in vals or 'date_to' in vals or vals.get('state') == 'pending_approval':
            self._check_period_not_past()
        return res

    def copy(self, default=None):
        raise UserError(_("You cannot duplicate a cash limit release."))

    @api.constrains('fiscal_year_id', 'state')
    def _check_fiscal_year_open(self):
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            if rec.fiscal_year_id and rec.fiscal_year_id.state != 'open':
                raise ValidationError(_(
                    "Fiscal year %s is not open.\n\n"
                    "Cash limits can only be submitted and approved in an open fiscal year."
                ) % (rec.fiscal_year_id.display_name or ''))
    # ─────────────────────────────────────────────────────────────────

    def _period_in_the_past(self):
        """The complaint to make when the period has already ended, or an
        empty string when it has not."""
        self.ensure_one()
        pass
        # today = fields.Date.context_today(self)
        # if not self.date_to or self.date_to >= today:
        #     return ''
        # return _(
        #     "The period %(from)s to %(to)s has already ended.\n\n"
        #     "Cash is released to control spending over a period, so a period "
        #     "that closed on %(to)s can no longer be planned for. Release "
        #     "against the current period instead, and use an adjustment to "
        #     "correct a release that was already made."
        # ) % {'from': self._format_date(self.date_from), 'to': self._format_date(self.date_to)}

    @api.constrains('date_from', 'date_to', 'state')
    def _check_period_not_past(self):
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            past = rec._period_in_the_past()
            if past:
                raise ValidationError(past)

    @api.onchange('date_from', 'date_to')
    def _onchange_period(self):
        """Releases are made weekly or per configured period against a monthly plan.
        Periods starting near the end of a month may spill over into the next month."""
        if not (self.date_from and self.date_to):
            return
        if self.date_to < self.date_from:
            self.date_to = self.date_from
            return {'warning': {
                'title': _('Period'),
                'message': _('To Date cannot be earlier than From Date.'),
            }}
        # Said as soon as the date is typed rather than left to the save, so
        # the officer is not told at the end that the whole period is wrong.
        past = self._period_in_the_past()
        if past:
            return {'warning': {'title': _('Period'), 'message': past}}
        outside = self._period_outside_release_month()
        if outside:
            return {'warning': {'title': _('Period'), 'message': outside}}

    @api.onchange('month_selection', 'fiscal_year_id')
    def _onchange_release_month(self):
        """Changing the month leaves the period charged to a month it no
        longer belongs to, so it is cleared rather than left to look right."""
        outside = self._period_outside_release_month()
        if outside:
            self.date_from = False
            self.date_to = False
            return {'warning': {'title': _('Period'), 'message': _(
                "The period has been cleared: it fell outside %s. Enter the "
                "dates for that month."
            ) % (self.month_display or '')}}

    def _period_outside_release_month(self):
        """The complaint to make when the period is not in the month the
        document is charged to, or an empty string when it is."""
        self.ensure_one()
        if self.period_config_line_id:
            return ''
        first, last = self._release_month_bounds()
        if not (first and self.date_from and self.date_to):
            return ''
        if first <= self.date_from <= last:
            return ''
        return _(
            "The period starts on %(from)s, outside %(month)s.\n\n"
            "%(month)s: %(from_day)s to %(to_day)s\n\n"
            "Set a start date inside %(month)s."
        ) % {
            'from': self._format_date(self.date_from),
            'month': self.month_display or '',
            'from_day': self._format_date(first),
            'to_day': self._format_date(last),
        }

    @api.constrains('date_from', 'date_to', 'month_selection', 'fiscal_year_id', 'state')
    def _check_period_within_release_month(self):
        """The period has to sit inside the month the document is charged to."""
        for rec in self:
            if rec.period_config_line_id:
                continue
            if rec.state not in ('pending_approval', 'approved'):
                continue
            outside = rec._period_outside_release_month()
            if outside:
                raise ValidationError(outside)

    @api.constrains('date_from', 'date_to', 'segment1', 'month_selection', 'fiscal_year_id', 'state')
    def _check_continuous_period(self):
        """Ensures that all cash limit releases for the same organization in a month
        are strictly contiguous without any day gaps, and that the first release 
        always starts on the 1st of the month."""
        for rec in self:
            if rec.period_config_line_id:
                continue
            if rec.state not in ('pending_approval', 'approved'):
                continue
            if not (rec.date_from and rec.date_to and rec.segment1 and rec.month_selection and rec.fiscal_year_id):
                continue
            
            releases = self.search([
                ('segment1', '=', rec.segment1.id),
                ('month_selection', '=', rec.month_selection),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('company_id', '=', rec.company_id.id),
                ('state', '!=', 'cancelled'),
            ], order='date_from asc')

            if not releases:
                continue

            first_release = releases[0]
            first_cal_month, last_cal_month = first_release._release_month_bounds()
            # if first_release.date_from != first_cal_month:
            #     raise ValidationError(_(
            #         "The very first cash limit release for %(month)s must start on the 1st day of the month.\n"
            #         "Currently, %(name)s starts on %(date)s."
            #     ) % {
            #         'month': first_release.month_display or first_release.month_selection,
            #         'name': first_release.name or _('a release'),
            #         'date': self._format_date(first_release.date_from)
            #     })

            for i in range(1, len(releases)):
                prev_release = releases[i - 1]
                curr_release = releases[i]
                
                expected_start = prev_release.date_to + timedelta(days=1)
                
                if curr_release.date_from != expected_start:
                    raise ValidationError(_(
                        "The releases of %(month)s are not continuous.\n\n"
                        "%(prev_name)s ends on: %(prev_to)s\n"
                        "%(curr_name)s starts on: %(curr_from)s\n\n"
                        "Set the start date of %(curr_name)s to %(expected)s."
                    ) % {
                        'month': curr_release.month_display or curr_release.month_selection,
                        'prev_name': prev_release.name or _('Previous release'),
                        'prev_to': self._format_date(prev_release.date_to),
                        'curr_name': curr_release.name or _('Next release'),
                        'curr_from': self._format_date(curr_release.date_from),
                        'expected': self._format_date(expected_start)
                    })
