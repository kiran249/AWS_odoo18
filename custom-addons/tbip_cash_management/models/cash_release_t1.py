from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero


class CashReleaseT1(models.Model):
    """Cash Limit Release — the Tier 1 document.

    The ministry releases an amount for a period inside one month, against its
    approved monthly cash plan. The table beneath breaks that amount out across
    the Tier 2 organisations underneath it: what each planned for the month,
    what it has already been given, what it carried forward unspent, and how
    much of the quarter's cumulative plan is still available once the releases
    already made are taken off.

    The money is not handed over here. That happens on the Sub Allocation
    raised against this release.
    """

    _name = 'cash.release.t1'
    _description = 'Cash Limit Release'
    _inherit = ['cash.release.common', 'mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'name desc'

    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        default=lambda self: _('New'),
        tracking=True,
    )
    line_ids = fields.One2many(
        'cash.release.t1.line',
        'release_id',
        string='Release Lines',
        copy=False,
    )

    # ─────────────────────────────────────────────
    # The plan the release draws on
    #
    # Resolved from the organisation, the year and the month rather than
    # picked: there is one approved Tier 1 plan for that combination, so
    # offering a choice would only be a chance to pick the wrong one.
    # ─────────────────────────────────────────────
    monthly_consolidated_cash_plan_id = fields.Many2one(
        'monthly.consolidated.cash.plan',
        string='Monthly Consolidated Cash Plan',
        compute='_compute_monthly_cash_plan',
        store=True,
        required=True,
        readonly=True,
        help='The approved Monthly Consolidated Cash Plan funding this release.',
    )
    monthly_cash_plan_id = fields.Many2one(
        'monthly.cash.plan',
        string='Monthly Cash Plan',
        compute='_compute_monthly_cash_plan',
        store=True,
        readonly=True,
    )
    monthly_cash_plan_display = fields.Char(
        string='Monthly Cash Plan',
        compute='_compute_monthly_cash_plan_display',
        help='The plan and the stage it stands at. A release drawn on a plan '
             'that is not yet approved is the mistake this is here to catch.',
    )
    monthly_planned_amount = fields.Monetary(
        string='Monthly Consolidated Plan Amount',
        compute='_compute_monthly_cash_plan',
        store=True,
        currency_field='currency_id',
        help='Formula: Sum of Planned Amount on the lines of the approved '
             'Monthly Consolidated Cash Plan of this organisation and month '
             '(the ministry and every organisation under it).',
    )
    unreleased_amount = fields.Monetary(
        string='Unreleased Amount',
        compute='_compute_monthly_cash_plan',
        store=True,
        currency_field='currency_id',
        help='Formula: Monthly Consolidated Plan Amount - Adjusted Release '
             'Amount - Previous Releases. Negative means the month is releasing '
             'more than the Monthly Consolidated Cash Plan allows.',
    )
    previous_release_amount = fields.Monetary(
        string='Previous Releases',
        compute='_compute_monthly_cash_plan',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Adjusted Release Amount on the other releases '
             'of this organisation and month (Pending Approval or Approved), '
             'drawn on the same Monthly Consolidated Cash Plan.',
    )
    released_to_t2_amount = fields.Monetary(
        string='Released to Tier 2',
        compute='_compute_released_to_t2',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Total T2 Allocation across approved sub '
             'allocations drawn against this release — what actually reached '
             'the Tier 2 organisations, with the ministry\'s own line and '
             'any undistributed remainder left out.',
    )
    undistributed_amount = fields.Monetary(
        string='Not Yet Distributed',
        compute='_compute_released_to_t2',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Total Available (Adjusted Release Amount + Carryforward) - '
             'Cash Limit Drawn by every sub allocation that is not cancelled (drafts included — money '
             'another officer has drawn is not free to draw again).',
    )
    projected_revenue_amount = fields.Monetary(
        string='Monthly Revenue Target (National)',
        compute='_compute_projected_revenue',
        currency_field='currency_id',
        help='Formula: Sum of Planned Amount on the approved revenue Monthly '
             'Cash Plans of the release month, for all organisations (Tier 1 '
             'and Tier 2) of the company. Debt plans are left out. This is a '
             'national target and does not depend on the organisation of this release.',
    )
    quarter_projected_revenue_amount = fields.Monetary(
        string='Quarter Revenue Target (National)',
        compute='_compute_projected_revenue',
        currency_field='currency_id',
        help='Formula: Monthly Revenue Target (National) over the three months '
             'of the quarter this release falls in.',
    )
    actual_revenue_collected_amount = fields.Monetary(
        string='Actual Revenue Collected (National)',
        compute='_compute_projected_revenue',
        currency_field='currency_id',
        help='Formula: Sum of Amount on the approved Revenue Receipts of the '
             'company dated in the release month, converted to the company '
             'currency. A cheque counts only once it is cleared. This is a '
             'national figure and does not depend on the organisation of this release.',
    )
    total_revenue_collected_amount = fields.Monetary(
        string='Total Revenue Collected',
        compute='_compute_total_revenue_vs_released',
        currency_field='currency_id',
        help='Formula: Sum of Amount on the approved Revenue Receipts of the '
             'company dated in the fiscal year of this release, all '
             'organisations and all months, converted to the company currency. '
             'A cheque counts only once it is cleared.',
    )
    total_cash_released_amount = fields.Monetary(
        string='Total Cash Released',
        compute='_compute_total_revenue_vs_released',
        currency_field='currency_id',
        help='Formula: Sum of Adjusted Release Amount on the T1 Releases of the '
             'company in the fiscal year of this release that are Pending '
             'Approval or Approved, all organisations and all months, plus this '
             'release while it is still a draft.',
    )
    released_exceeds_revenue = fields.Boolean(
        string='Released Exceeds Revenue',
        compute='_compute_total_revenue_vs_released',
        help='Set when Total Cash Released is more than Total Revenue Collected.',
    )
    utilized_amount = fields.Monetary(
        string='Utilized Amount',
        compute='_compute_header_utilized_amount',
        currency_field='currency_id',
        help='Formula: Sum of Utilized Amount on the lines of the approved T1 '
             'and T2 Allocations drawn on this release. Payments are counted '
             'on the allocations only; the release is the bulk ceiling.',
    )
    t1_own_utilized_amount = fields.Monetary(
        string='Tier 1 Own Utilized Amount',
        compute='_compute_header_utilized_amount',
        currency_field='currency_id',
        help='Formula: Sum of Utilized Amount on the ministry\'s own lines of the '
             'approved T1 and T2 Allocations drawn on this release.',
    )

    # ─────────────────────────────────────────────
    # Adjustments
    #
    # Only Tier 1 is adjustable. Tier 1 is where money enters the release
    # chain; a sub allocation only spreads what it was given, so its total is
    # defined by the document above it rather than adjusted in its own right.
    # ─────────────────────────────────────────────
    adjustment_ids = fields.One2many(
        'cash.release.t1.adjustment',
        'release_id',
        string='Adjustments',
        copy=False,
    )
    total_adjustment_amount = fields.Monetary(
        string='Total Adjustment',
        compute='_compute_adjusted_release_amount',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Signed Amount from all approved adjustments (approved increases less approved decreases).',
    )
    adjusted_release_amount = fields.Monetary(
        string='Adjusted Release Amount',
        compute='_compute_adjusted_release_amount',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Amount + Total Adjustment (the original amount plus every approved adjustment).',
    )
    carry_forward_amount = fields.Monetary(
        string='Carryforward',
        compute='_compute_t1_carry_forward',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Total Available of the previous approved release of '
             'this organisation in the same month (the latest one that ended '
             'before this release starts) - what its Sub Allocations used. '
             'That carries the amount no Sub Allocation drew, the Unallocated '
             'Amount of its approved Sub Allocations, and what was allocated '
             'to organisations but not paid (Utilized Amount) in its period. '
             'A draft or pending Sub Allocation still holds its whole Cash '
             'Limit Drawn.',
    )
    total_available_amount = fields.Monetary(
        string='Total Available',
        compute='_compute_t1_carry_forward',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Adjusted Release Amount + Carryforward.',
    )

    # ─────────────────────────────────────────────
    # Plan position (the cards and the Plan Utilisation panel)
    # ─────────────────────────────────────────────
    period_label = fields.Char(
        string='Release Period',
        compute='_compute_plan_position',
        help='Month and period of the release, e.g. November 2027 - P1.',
    )
    period_count = fields.Integer(
        string='Periods in Month',
        compute='_compute_plan_position',
        help='Active release periods configured for the month (1 when none).',
    )
    period_plan_amount = fields.Monetary(
        string='Weekly Plan',
        compute='_compute_plan_position',
        currency_field='currency_id',
        help='Formula: Monthly Consolidated Plan Amount / Periods in Month (equal distribution).',
    )
    available_to_release_amount = fields.Monetary(
        string='Available to Release',
        compute='_compute_plan_position',
        currency_field='currency_id',
        help='Formula: Weekly Plan, never more than Monthly Consolidated Plan Amount - '
             'Previous Releases. A guide: only the monthly total is enforced.',
    )
    total_released_amount = fields.Monetary(
        string='Total Released',
        compute='_compute_plan_position',
        currency_field='currency_id',
        help='Formula: Previous Releases + Adjusted Release Amount (this release).',
    )
    remaining_plan_amount = fields.Monetary(
        string='Remaining Plan Amount',
        compute='_compute_plan_position',
        currency_field='currency_id',
        help='Formula: Monthly Consolidated Plan Amount - Total Released.',
    )
    released_percent = fields.Float(
        string='Released %',
        compute='_compute_plan_position',
        help='Formula: Total Released / Monthly Consolidated Plan Amount x 100.',
    )

    # Fields whose stored value is read off *other* releases, and so can
    # never be kept current by @api.depends alone.
    _PLAN_SIBLING_FIELDS = ('previous_release_amount', 'unreleased_amount')

    # Writing any of these changes what the other releases on the same plan
    # see, because _other_releases_for_plan_amount sums exactly them.
    _PLAN_SIBLING_TRIGGERS = frozenset({
        'state', 'release_amount', 'monthly_cash_plan_id',
        'monthly_consolidated_cash_plan_id',
        'fiscal_year_id', 'segment1', 'month_selection',
    })

    def _recompute_plan_siblings(self):
        """Mark the other releases on the same monthly cash plan stale.

        Previous Releases and Unreleased Amount are stored, and both come from
        a search over sibling releases. No @api.depends can express "another
        record of my own model matched a domain", so approving a second
        release left the first one's stored figures frozen at the moment it
        was last touched. The guard never drifted — _check_release_within_plan
        re-runs the helper live — but the screen, the tracked values and the
        list-view totals all showed a month with more headroom than it had.
        """
        for rec in self:
            if not (rec.fiscal_year_id and rec.segment1 and rec.month_selection):
                continue
            record_id = rec._origin_id()
            domain = [
                ('company_id', '=', rec.company_id.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('segment1', '=', rec.segment1.id),
                ('month_selection', '=', rec.month_selection),
            ]
            if record_id:
                domain.append(('id', '!=', record_id))
            siblings = self.search(domain)
            for name in self._PLAN_SIBLING_FIELDS:
                self.env.add_to_compute(self._fields[name], siblings)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'cash.release.t1'
                ) or _('New')
        records = super().create(vals_list)
        records._recompute_plan_siblings()
        return records

    def write(self, vals):
        if vals.get('state') in ('draft', 'cancelled') and not self.env.context.get('skip_plan_check'):
            if vals.get('state') == 'cancelled':
                T2 = self.env['cash.release.t2']
                for rec in self:
                    record_id = rec._origin_id()
                    if record_id:
                        drawn = T2.search([
                            ('t1_release_id', '=', record_id),
                            ('state', '!=', 'cancelled'),
                        ])
                        if drawn:
                            raise UserError(_(
                                "%(name)s cannot be cancelled while Sub Allocations are drawn on it.\n\n"
                                "Active Sub Allocations: %(refs)s\n\n"
                                "Cancel them first."
                            ) % {'name': rec.name or _('This release'),
                                 'refs': ', '.join(drawn.mapped('name'))})

                    adjustments = rec.adjustment_ids.filtered(lambda a: a.state != 'cancelled')
                    if adjustments:
                        raise UserError(_(
                            "%(name)s cannot be cancelled while it has adjustments.\n\n"
                            "Active Adjustments: %(refs)s\n\n"
                            "Cancel them first."
                        ) % {'name': rec.name or _('This release'),
                             'refs': ', '.join(adjustments.mapped('name'))})

            return self.with_context(skip_plan_check=True).write(vals)

        leaving = self if self._PLAN_SIBLING_TRIGGERS & set(vals) else self.browse()

        res = super().write(vals)

        if leaving:
            leaving.with_context(skip_plan_check=True)._recompute_plan_siblings()

        # Business Validation on State Transition to pending_approval or approved
        if vals.get('state') in ('pending_approval', 'approved'):
            self._check_release_within_plan()
            for rec in self:
                if float_compare(
                    rec.release_amount, 0.0, precision_digits=2
                ) <= 0:
                    raise UserError(_(
                        "%s has no release amount.\n\n"
                        "Enter the Release Amount before submitting."
                    ) % (rec.name or _('This release')))

        if vals.get('state') == 'pending_approval':
            self._check_released_within_revenue()

        return res

    @api.depends(
        'fiscal_year_id', 'segment1', 'month_selection', 'month_index',
        'company_id', 'release_amount', 'adjusted_release_amount',
        'date_from', 'date_to',
    )
    def _compute_monthly_cash_plan(self):
        """The approved cash plan behind this release, and the ceiling it funds.

        A Tier 1 release covers the entire ministry portfolio: its own operations
        plus all subordinate Tier 2 departments underneath it.
        Therefore, this resolves strictly the approved Monthly Consolidated Cash Plan,
        setting the ceiling to the consolidated portfolio amount.
        No standalone Tier 1 Monthly Cash Plan is accepted as ceiling.
        """
        MonthlyConsolidatedPlan = self.env['monthly.consolidated.cash.plan']
        for rec in self:
            if not (rec.fiscal_year_id and rec.segment1 and rec.month_selection):
                rec.monthly_consolidated_cash_plan_id = False
                rec.monthly_cash_plan_id = False
                rec.monthly_planned_amount = 0.0
                rec.previous_release_amount = 0.0
                rec.unreleased_amount = 0.0
                continue

            consolidated_plan = MonthlyConsolidatedPlan.search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('segment1', '=', rec.segment1.id),
                ('month_selection', '=', rec.month_selection),
                ('tier', '=', 'tier1'),
                ('plan_type', '=', 'expenditure'),
                ('state', '=', 'approved'),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)

            if consolidated_plan:
                rec.monthly_consolidated_cash_plan_id = consolidated_plan
                rec.monthly_cash_plan_id = False
                rec.monthly_planned_amount = sum(consolidated_plan.line_ids.mapped('planned_amount'))
            else:
                rec.monthly_consolidated_cash_plan_id = False
                rec.monthly_cash_plan_id = False
                rec.monthly_planned_amount = 0.0

            total_other_released = rec._other_releases_for_plan_amount()

            rec.previous_release_amount = total_other_released
            rec.unreleased_amount = (
                rec.monthly_planned_amount - (rec.adjusted_release_amount + total_other_released)
            )

    @api.depends(
        'monthly_planned_amount', 'previous_release_amount',
        'adjusted_release_amount', 'release_amount',
        'period_config_line_id', 'month_display', 'fiscal_year_id',
        'month_selection', 'company_id',
    )
    def _compute_plan_position(self):
        PeriodLine = self.env['cash.release.period.config.line']
        for rec in self:
            count = 0
            if rec.fiscal_year_id and rec.month_selection:
                count = PeriodLine.search_count([
                    ('config_id.company_id', '=', rec.company_id.id),
                    ('config_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                    ('config_id.state', '=', 'active'),
                    ('month_selection', '=', rec.month_selection),
                    ('state', '=', 'active'),
                ])
            rec.period_count = count or 1
            rec.period_label = ' - '.join(filter(None, [
                rec.month_display, rec.period_config_line_id.name]))
            planned = rec.monthly_planned_amount
            rec.period_plan_amount = planned / rec.period_count
            rec.available_to_release_amount = max(min(
                rec.period_plan_amount, planned - rec.previous_release_amount), 0.0)
            # Before the first save the stored adjusted amount is not computed yet.
            this_release = rec.adjusted_release_amount or rec.release_amount
            rec.total_released_amount = rec.previous_release_amount + this_release
            rec.remaining_plan_amount = planned - rec.total_released_amount
            rec.released_percent = (
                rec.total_released_amount / planned * 100.0 if planned else 0.0)

    def _other_releases_for_plan_amount(self):
        """What other live releases have already taken out of this month's plan.

        Approved and awaiting-approval releases both count: money that is
        through review and money that is on its way through it equally stand
        between this release and the plan's remaining headroom.
        """
        self.ensure_one()
        record_id = self._origin_id()
        if not (self.fiscal_year_id and self.segment1 and self.month_selection):
            return 0.0
        domain = [
            ('company_id', '=', self.company_id.id),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1', '=', self.segment1.id),
            ('month_selection', '=', self.month_selection),
            ('state', 'in', ('pending_approval', 'approved')),
        ]
        if record_id:
            domain.append(('id', '!=', record_id))
        others = self.search(domain)
        return sum(others.mapped('adjusted_release_amount'))

    @api.depends(
        'monthly_consolidated_cash_plan_id',
        'monthly_consolidated_cash_plan_id.state',
    )
    def _compute_monthly_cash_plan_display(self):
        for rec in self:
            plan = rec.monthly_consolidated_cash_plan_id
            if not plan:
                rec.monthly_cash_plan_display = ''
                continue
            stage = dict(
                plan._fields['state']._description_selection(self.env)
            ).get(plan.state, plan.state)
            rec.monthly_cash_plan_display = '%s (%s)' % (plan.display_name or plan.name, stage)

    def action_view_monthly_cash_plan(self):
        self.ensure_one()
        if self.monthly_consolidated_cash_plan_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Monthly Consolidated Cash Plan'),
                'res_model': 'monthly.consolidated.cash.plan',
                'view_mode': 'form',
                'res_id': self.monthly_consolidated_cash_plan_id.id,
                'target': 'current',
            }
        return False

    @api.depends(
        'release_amount',
        'adjustment_ids.state',
        'adjustment_ids.signed_amount',
    )
    def _compute_adjusted_release_amount(self):
        for rec in self:
            rec.total_adjustment_amount = sum(
                rec.adjustment_ids.filtered(
                    lambda a: a.state == 'approved'
                ).mapped('signed_amount')
            )
            rec.adjusted_release_amount = (
                rec.release_amount + rec.total_adjustment_amount
            )



    @api.depends('release_amount', 'adjusted_release_amount', 'total_available_amount')
    def _compute_released_to_t2(self):
        """What has gone down, and what is still free to be drawn.

        The two answer different questions and count different documents.

        Released to Tier 2 is money that actually reached the departments, so
        it reads the *lines* of approved sub allocations — their Total T2
        Allocation — and not the header's Cash Limit Drawn. A sub allocation
        may draw 100 and allocate 60, which is allowed and approvable, and the
        header figure counted the 40 it never handed down as released. It also
        leaves out the ministry's own line, which is the share kept rather
        than released, so the field says what its name says.

        Not Yet Distributed is what a *new* sub allocation could still draw,
        which is a different measure: it is the draw that matters there, not
        the allocation, and everything not cancelled counts — money another
        officer has drawn, even on a draft, is not free to draw again.

        Neither field can be expressed in @api.depends: both are read by
        searching cash.release.t2, which is not reachable from this record.
        cash.release.t2 invalidates them on create, write and unlink instead.
        """
        T2 = self.env['cash.release.t2']
        for rec in self:
            # An unsaved release has nothing drawn against it, and its id is a
            # NewId that a search domain cannot take.
            record_id = rec._origin_id()
            drawn = T2.search([
                ('t1_release_id', '=', record_id),
                ('state', '!=', 'cancelled'),
            ]) if record_id else T2.browse()
            rec.released_to_t2_amount = sum(
                drawn.filtered(lambda t: t.state == 'approved')
                .mapped('distributed_amount')
            )
            # An approved sub allocation holds only what it allocated; the
            # rest is free to draw again (cash.release.t2._held_on_release).
            rec.undistributed_amount = (
                rec.total_available_amount - drawn._held_on_release()
            )

    def _amount_drawn(self, exclude_t2_id=False):
        """What every live sub allocation has taken off this release.

        The floor under the release total. Distinct from Released to Tier 2,
        which reports only what approved sub allocations handed down: a draft
        or pending sub allocation is holding its draw, and cutting the release
        under it would leave that document drawing money the release no longer
        has. Guards use this; the screen reports the other.
        """
        self.ensure_one()
        return (
            self.total_available_amount
            - self._amount_available_to_draw(exclude_t2_id=exclude_t2_id)
        )

    def _amount_available_to_draw(self, exclude_t2_id=False):
        """What a sub allocation may still take from this release.

        A release does not have to be spent in one go. It can be drawn on by
        several sub allocations — a ministry may hand money down in stages as
        the month's needs firm up — so this answers what is left after every
        live draw against it, optionally leaving one document out so that a
        sub allocation being edited does not count against itself.
        """
        self.ensure_one()
        record_id = self._origin_id()
        if not record_id:
            return self.total_available_amount
        domain = [
            ('t1_release_id', '=', record_id),
            ('state', '!=', 'cancelled'),
        ]
        if exclude_t2_id:
            domain.append(('id', '!=', exclude_t2_id))
        drawn = self.env['cash.release.t2'].search(domain)
        return self.total_available_amount - drawn._held_on_release()

    @api.depends('fiscal_year_id', 'month_selection', 'month_index', 'company_id')
    def _compute_projected_revenue(self):
        """National revenue target and actual collection of the release month.

        Shown beside what is being released: a release is only as sound as
        the money expected to arrive behind it. Both figures are national
        (every organisation of the company), not the releasing ministry's.
        """
        for rec in self:
            cal_month = rec._cal_month_of_index(rec.month_index)
            months = [cal_month] if cal_month else []
            rec.projected_revenue_amount = sum(
                rec._national_revenue_forecast(months))
            rec.quarter_projected_revenue_amount = sum(
                rec._national_revenue_forecast(rec._quarter_cal_months()))
            rec.actual_revenue_collected_amount = (
                rec._national_revenue_collected(months))

    @api.depends('fiscal_year_id', 'company_id', 'state', 'adjusted_release_amount')
    def _compute_total_revenue_vs_released(self):
        """Fiscal-year totals across all organisations and months: revenue
        collected against cash released, to warn when releases run ahead of
        the money that has come in."""
        for rec in self:
            fy = rec.fiscal_year_id
            if not (fy and fy.date_from and fy.date_to):
                rec.total_revenue_collected_amount = 0.0
                rec.total_cash_released_amount = 0.0
                rec.released_exceeds_revenue = False
                continue
            collected = rec._revenue_collected_between(fy.date_from, fy.date_to)
            record_id = rec._origin_id()
            others = self.search([
                ('fiscal_year_id', '=', fy.id),
                ('company_id', '=', rec.company_id.id),
                ('state', 'in', ('pending_approval', 'approved')),
            ] + ([('id', '!=', record_id)] if record_id else []))
            released = sum(others.mapped('adjusted_release_amount'))
            if rec.state != 'cancelled':
                released += rec.adjusted_release_amount
            currency = rec.currency_id or rec.company_id.currency_id
            rec.total_revenue_collected_amount = collected
            rec.total_cash_released_amount = released
            rec.released_exceeds_revenue = (
                currency.compare_amounts(released, collected) > 0)

    def _check_released_within_revenue(self):
        """On submit: Total Cash Released (this release included) cannot be
        more than Total Revenue Collected."""
        for rec in self:
            if not rec.released_exceeds_revenue:
                continue
            currency = rec.currency_id or rec.company_id.currency_id
            raise ValidationError(_(
                "%(name)s cannot be submitted: Total Cash Released is more than "
                "Total Revenue Collected.\n\n"
                "Total Cash Released (Fiscal Year %(fy)s, all organisations and "
                "months, this release included): %(released)s\n"
                "Total Revenue Collected: %(collected)s"
            ) % {
                'name': rec.name or _('This release'),
                'fy': rec.fiscal_year_id.display_name or '',
                'released': currency.format(rec.total_cash_released_amount),
                'collected': currency.format(rec.total_revenue_collected_amount),
            })

    def _allocation_lines(self):
        """Lines of the approved T1 and T2 Allocations drawn on this release."""
        self.ensure_one()
        record_id = self._origin_id()
        if not record_id:
            return self.env['cash.release.t2.line']
        return self.env['cash.release.t2.line'].search([
            ('release_id.t1_release_id', '=', record_id),
            ('release_id.state', '=', 'approved'),
        ])

    @api.depends('state', 'date_from', 'date_to')
    def _compute_header_utilized_amount(self):
        """The release is a bulk ceiling: payments are counted on the
        allocations made from it, and the release only adds them up."""
        for rec in self:
            lines = rec._allocation_lines()
            rec.utilized_amount = sum(lines.mapped('utilized_amount'))
            rec.t1_own_utilized_amount = sum(
                lines.filtered('is_own_allocation').mapped('utilized_amount'))

    @api.onchange('monthly_consolidated_cash_plan_id')
    def _onchange_monthly_cash_plan_id(self):
        self._compute_monthly_cash_plan()
        self._compute_t1_carry_forward()

    @api.depends(
        'segment1', 'fiscal_year_id', 'month_selection',
        'date_from', 'date_to', 'company_id', 'adjusted_release_amount'
    )
    def _compute_t1_carry_forward(self):
        """Carryforward: what the previous release of the month left
        unallocated.

        The previous release is the latest approved release of the same
        organisation and month that ended before this one starts. What it
        left is its Total Available less what its Sub Allocations used
        (cash.release.t2._used_after_period): the amount no Sub Allocation
        drew, the Unallocated Amount of its approved Sub Allocations, and
        what their lines allocated but the organisations did not pay during
        the period. A line cannot be paid from once its period is over, so
        that money would otherwise be stranded.

        The previous release's own Total Available already includes what it
        carried in, so the leftover passes down the chain once, without
        counting an older release twice. Once carried, the previous release
        is no longer offered on a new Sub Allocation (_carried_forward_to).
        """
        for rec in self:
            carry = rec._carry_forward_value()
            rec.carry_forward_amount = carry
            rec.total_available_amount = rec.adjusted_release_amount + carry

    def _carry_forward_value(self):
        """Carryforward worked out directly, without reading the computed
        fields of the previous release.

        Odoo computes these fields for a whole batch of releases at once, in
        list order (newest first). Reading the previous release's Total
        Available from inside that batch returned 0 before it was computed,
        so the carry came out 0 on screens that loaded several releases.
        """
        self.ensure_one()
        previous = self._previous_release()
        if not previous:
            return 0.0
        total = previous.adjusted_release_amount + previous._carry_forward_value()
        drawn = self.env['cash.release.t2'].search([
            ('t1_release_id', '=', previous.id),
            ('state', '!=', 'cancelled'),
        ])
        return max(total - drawn._used_after_period(), 0.0)

    def _previous_release(self):
        """The latest approved release of the same organisation and month
        that ended before this one starts."""
        self.ensure_one()
        if not (self.segment1 and self.date_from and self.fiscal_year_id
                and self.month_selection):
            return self.browse()
        record_id = self._origin_id()
        domain = [
            ('segment1', '=', self.segment1.id),
            ('state', '=', 'approved'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('month_selection', '=', self.month_selection),
            ('date_to', '<', self.date_from),
        ]
        if record_id:
            domain.append(('id', '!=', record_id))
        return self.search(domain, order='date_to desc, id desc', limit=1)

    def _carried_forward_to(self):
        """The later release (Pending Approval or Approved) of the same
        organisation and month that this release's leftover is carried into.
        While one exists, this release is not offered on a new Sub Allocation,
        so its leftover cannot be drawn twice."""
        self.ensure_one()
        record_id = self._origin_id()
        if not (record_id and self.segment1 and self.date_to
                and self.fiscal_year_id and self.month_selection):
            return self.browse()
        return self.search([
            ('id', '!=', record_id),
            ('segment1', '=', self.segment1.id),
            ('state', 'in', ('pending_approval', 'approved')),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('month_selection', '=', self.month_selection),
            ('date_from', '>', self.date_to),
        ], order='date_from, id', limit=1)

    @api.onchange('segment1', 'fiscal_year_id', 'month_selection')
    def _onchange_scope(self):
        """The table describes one organisation in one month; changing either
        leaves it describing something else, so it is rebuilt.

        Rebuilt rather than emptied and left for the officer to fetch. Every
        figure on a line is computed from the scope above it, so there is
        nothing on a line worth keeping and nothing to decide — an empty table
        is just a release with its evidence missing.
        """
        if self.line_ids:
            self.line_ids = [(5, 0, 0)]
        if self.segment1 and self.fiscal_year_id and self.month_selection:
            self.line_ids = [
                (0, 0, {'segment1': organisation.id})
                for organisation in self._subordinate_organisations()
            ]

            # Enforce approved Monthly Consolidated Cash Plan existence with immediate popup warning
            consolidated_plan = self.env['monthly.consolidated.cash.plan'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('segment1', '=', self.segment1.id),
                ('month_selection', '=', self.month_selection),
                ('tier', '=', 'tier1'),
                ('plan_type', '=', 'expenditure'),
                ('state', '=', 'approved'),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

            if not consolidated_plan:
                return {
                    'warning': {
                        'title': _("No Approved Consolidated Cash Plan"),
                        'message': _(
                            "No approved Monthly Consolidated Cash Plan found for %(org)s in %(month)s.\n\n"
                            "A Tier 1 Cash Limit Release strictly requires an approved Monthly Consolidated Cash Plan. "
                            "Please ensure the consolidated cash plan is prepared and approved before releasing funds."
                        ) % {
                            'org': self.segment1.display_name or self.segment1.name or '',
                            'month': self.month_display or self.month_selection or '',
                        }
                    }
                }

    # ─────────────────────────────────────────────
    # Rules
    # ─────────────────────────────────────────────
    @api.constrains('monthly_consolidated_cash_plan_id')
    def _check_monthly_consolidated_cash_plan_required(self):
        for rec in self:
            if not rec.monthly_consolidated_cash_plan_id:
                raise ValidationError(_(
                    "There is no approved Monthly Consolidated Cash Plan for %(org)s in %(month)s.\n\n"
                    "Consolidate and approve the month's cash plans first."
                ) % {
                    'org': rec.segment1.display_name or rec.segment1.name or '',
                    'month': rec.month_display or rec.month_selection or '',
                })

    @api.constrains('date_from', 'date_to', 'segment1', 'company_id', 'state')
    def _check_no_overlapping_period(self):
        """One organisation cannot have two releases covering the same day."""
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            if not (rec.date_from and rec.date_to):
                continue
            if rec.date_to < rec.date_from:
                raise ValidationError(_(
                    "The To Date cannot be earlier than the From Date."
                ))

            clash = rec._find_overlapping_period()
            if clash:
                raise ValidationError(_(
                    "%(name)s overlaps another release of %(org)s.\n\n"
                    "%(name)s: %(from)s to %(to)s\n"
                    "%(other)s: %(other_from)s to %(other_to)s\n\n"
                    "Change the dates, or cancel %(other)s."
                ) % {
                    'org': rec.segment1.display_name or '',
                    'name': rec.name or _('This release'),
                    'from': rec._format_date(rec.date_from),
                    'to': rec._format_date(rec.date_to),
                    'other': clash.name or '',
                    'other_from': rec._format_date(clash.date_from),
                    'other_to': rec._format_date(clash.date_to),
                })

    @api.constrains(
        'release_amount', 'monthly_planned_amount', 'segment1',
        'fiscal_year_id', 'month_selection', 'state',
    )
    def _check_release_within_plan(self):
        """The releases of a month together cannot exceed the month's approved
        plan (FPDD FIN.P11 general rule). Checked on every save, drafts
        included: this release plus the organisation's other releases of the
        month that are approved or awaiting approval."""
        if self.env.context.get('skip_plan_check'):
            return
        for rec in self:
            if rec.state == 'cancelled':
                continue

            if float_compare(rec.release_amount, 0.0, precision_digits=2) < 0:
                raise ValidationError(_(
                    "The release amount cannot be negative."
                ))

            if not rec.month_selection or not rec.segment1:
                continue

            total_other_released = rec._other_releases_for_plan_amount()
            total_requested = rec.adjusted_release_amount
            total = total_requested + total_other_released
            planned = rec.monthly_planned_amount
            currency = rec.currency_id

            if float_compare(total, planned, precision_rounding=currency.rounding or 0.01) > 0:
                raise ValidationError(_(
                    "The cash limit releases of %(org)s for %(month)s exceed "
                    "the approved Monthly Consolidated Cash Plan.\n\n"
                    "Approved Monthly Consolidated Cash Plan: %(planned)s\n"
                    "Other releases of the month: %(others)s\n"
                    "This release: %(this)s\n\n"
                    "Reduce this release to %(available)s or less."
                ) % {
                    'planned': currency.format(planned),
                    'org': rec.segment1.display_name or '',
                    'month': rec.month_display or rec.month_selection,
                    'others': currency.format(total_other_released),
                    'this': currency.format(total_requested),
                    'available': currency.format(max(planned - total_other_released, 0.0)),
                })

    @api.constrains('release_amount', 'adjusted_release_amount', 'state', 'carry_forward_amount', 'total_available_amount')
    def _check_minimum_release_amount(self):
        """A T1 release cannot be cut below what sub allocations have drawn."""
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            drawn = rec._amount_drawn()
            if float_compare(
                rec.total_available_amount, drawn, precision_digits=2
            ) < 0:
                raise ValidationError(_(
                    "%(name)s cannot be less than what its Sub Allocations hold.\n\n"
                    "Held by Sub Allocations: %(drawn)s\n"
                    "New release total: %(new_total)s\n\n"
                    "Keep the release at %(drawn)s or more, or reduce or "
                    "cancel the Sub Allocations first."
                ) % {
                    'name': rec.name or _('This release'),
                    'drawn': rec._fmt(drawn),
                    'new_total': rec._fmt(rec.total_available_amount),
                })

    def unlink(self):
        if any(rec.state == 'approved' for rec in self):
            raise UserError(_(
                "An approved release cannot be deleted. Cancel it instead."
            ))
        scopes = [
            (rec.company_id.id, rec.fiscal_year_id.id, rec.segment1.id, rec.month_selection)
            for rec in self if rec.fiscal_year_id and rec.segment1 and rec.month_selection
        ]
        res = super().unlink()
        for comp_id, fy_id, seg_id, month in scopes:
            others = self.search([
                ('company_id', '=', comp_id),
                ('fiscal_year_id', '=', fy_id),
                ('segment1', '=', seg_id),
                ('month_selection', '=', month),
            ])
            for name in self._PLAN_SIBLING_FIELDS:
                self.env.add_to_compute(self._fields[name], others)
        return res

    def action_view_adjustments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Adjustments'),
            'res_model': 'cash.release.t1.adjustment',
            'view_mode': 'list,form',
            'domain': [('release_id', '=', self.id)],
            'context': {'default_release_id': self.id},
        }

    def action_view_sub_allocations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sub Allocations'),
            'res_model': 'cash.release.t2',
            'view_mode': 'list,form',
            'domain': [('t1_release_id', '=', self.id)],
            'context': {'default_t1_release_id': self.id},
        }


class CashReleaseT1Line(models.Model):
    """One Tier 2 organisation's standing, as the releasing ministry sees it.

    Every figure here is computed. Nothing on a line is entered and nothing is
    handed out: the line says what this organisation planned for the month,
    what it has already been given, what it carried forward unspent and what
    the quarter still holds for it — the evidence behind the amount being
    released. The split of that amount is made on the sub allocation.
    """

    _name = 'cash.release.t1.line'
    _description = 'Cash Limit Release Line'
    _order = 'segment1, id'

    release_id = fields.Many2one(
        'cash.release.t1',
        string='Cash Limit Release',
        required=True,
        ondelete='cascade',
        index=True,
    )
    row_number = fields.Integer(
        string='#',
        compute='_compute_row_number',
        help='Technical: the line\'s position in the table, so the printed '
             'release and the screen number the rows the same way.',
    )
    company_id = fields.Many2one(
        related='release_id.company_id', store=True, readonly=True,
    )
    currency_id = fields.Many2one(
        related='release_id.currency_id', store=True, readonly=True,
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organisation',
        required=True,
        domain="[('tier_type_id.tier', '=', '2')]",
    )
    month_plan_amount = fields.Monetary(
        string='Monthly MCP',
        compute='_compute_amounts',
        currency_field='currency_id',
        help="This organisation's approved monthly cash plan for the month.",
    )
    previous_release_amount = fields.Monetary(
        string='Previous Released',
        compute='_compute_amounts',
        currency_field='currency_id',
        help='What this organisation has already been given for the month on '
             'other releases, approved or awaiting approval.',
    )
    carry_forward_amount = fields.Monetary(
        string='Carry Forward',
        compute='_compute_amounts',
        currency_field='currency_id',
        help='Released to this organisation in an earlier month of the year '
             'and not spent by the time this period opens. Earlier weeks of '
             'this same month are not carried: the month\'s own plan already '
             'accounts for what it has allocated.',
    )
    month_commitment_amount = fields.Monetary(
        string='Commitments',
        compute='_compute_amounts',
        currency_field='currency_id',
        help='What this organisation has already committed for the month.',
    )
    quarter_plan_amount = fields.Monetary(
        string='Quarter Cumulative Cash Plan',
        compute='_compute_amounts',
        currency_field='currency_id',
    )
    quarter_released_amount = fields.Monetary(
        string='Releases Done',
        compute='_compute_amounts',
        currency_field='currency_id',
        help='Sub allocations already made to this organisation inside the '
             'quarter, approved or awaiting approval, excluding any raised '
             'against this release.',
    )
    available_quarter_amount = fields.Monetary(
        string='Available Quarter Cumulative Cash Plan',
        compute='_compute_amounts',
        currency_field='currency_id',
        help='Quarter cumulative cash plan less the releases already done.',
    )
    utilized_amount = fields.Monetary(
        string='Utilized Amount',
        compute='_compute_utilized_amount',
        currency_field='currency_id',
    )

    @api.depends('release_id.line_ids')
    def _compute_row_number(self):
        """The line's place in its own table.

        Read off the parent's ordered lines rather than stored, so inserting
        or removing a row renumbers the rest instead of leaving a gap.
        """
        for line in self:
            siblings = line.release_id.line_ids
            line.row_number = (
                list(siblings).index(line) + 1 if line in siblings else 0
            )

    @api.depends(
        'segment1',
        'release_id.fiscal_year_id',
        'release_id.month_selection',
        'release_id.month_index',
        'release_id.date_from',
        'release_id.date_to',
        'release_id.company_id',
    )
    def _compute_amounts(self):
        for line in self:
            release = line.release_id
            if not (release and line.segment1):
                line.month_plan_amount = 0.0
                line.previous_release_amount = 0.0
                line.carry_forward_amount = 0.0
                line.month_commitment_amount = 0.0
                line.quarter_plan_amount = 0.0
                line.quarter_released_amount = 0.0
                line.available_quarter_amount = 0.0
                continue

            cal_month = release._cal_month_of_index(release.month_index)
            line.month_plan_amount = release._cash_plan_amount(
                line.segment1, [cal_month] if cal_month else [],
            )
            # The sub allocations this release will itself raise are left out:
            # they are this release reaching the organisation, not a previous
            # one, and counting them would make the column double back on the
            # figure sitting beside it.
            line.previous_release_amount = release._allocated_to_org_in_month(
                line.segment1, exclude_t1_id=release._origin_id(),
            )
            line.carry_forward_amount = release._carry_forward_amount(line.segment1)
            # Calendar month, not the fiscal-year position: a commitment is
            # dated, and the two only coincide in a January-start year.
            line.month_commitment_amount = release._commitment_amount(
                line.segment1, [cal_month] if cal_month else [],
            )
            # Signed, exactly like month_plan_amount above it. The old abs()
            # was justified by revenue and expenditure lines having different
            # signs, but _cash_plan_amount filters on plan_type, so only one
            # convention ever reaches this sum. Keeping the abs() meant a
            # negative plan read negative for the month and positive for the
            # quarter, and the two columns moved in opposite directions off
            # the very same plan lines.
            line.quarter_plan_amount = release._cash_plan_amount(
                line.segment1, release._quarter_cal_months(),
            )
            # This release's own sub allocations left out, the same way
            # previous_release_amount above leaves them out. Counting them
            # here charged the quarter for money the column beside it had
            # just excluded, so Available Quarter understated by whatever
            # this release had already handed down.
            line.quarter_released_amount = release._released_in_quarter(
                line.segment1, exclude_t1_id=release._origin_id(),
            )
            line.available_quarter_amount = (
                line.quarter_plan_amount - line.quarter_released_amount
            )

    @api.depends('segment1', 'release_id.date_from', 'release_id.date_to', 'release_id.state')
    def _compute_utilized_amount(self):
        """What the organisation paid out of the allocations made to it from
        this release."""
        for line in self:
            release = line.release_id
            if not release or release.state != 'approved' or not line.segment1:
                line.utilized_amount = 0.0
                continue
            org_id = release._origin_id(line.segment1)
            line.utilized_amount = sum(release._allocation_lines().filtered(
                lambda l: l.segment1.id == org_id).mapped('utilized_amount'))

    _sql_constraints = [
        ('unique_org_per_release',
         'unique(release_id, segment1)',
         'A Tier 2 organisation can appear only once on a release.'),
    ]
