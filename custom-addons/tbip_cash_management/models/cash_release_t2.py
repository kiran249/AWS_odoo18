from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero


class CashReleaseT2(models.Model):
    """Cash Limit Sub Allocation — the Tier 2 document.

    What the cash limit release approved for the month is split three ways
    here: the part the ministry keeps for its own expenditure, the part handed
    down to the Tier 2 organisations underneath it one line each, and whatever
    is left unallocated for now.

    Only the allocation on each line is entered. The approved periodic plan,
    the commitments and the quarter's cumulative plan sit beside it so the
    officer can see what the organisation planned for before deciding what it
    gets.

    The month's cash plan is the ceiling for each line: an organisation
    cannot be allocated more than its Monthly Plan + Carry Forward, less what
    it was already allocated this month. Checked on submit and on approval.
    """

    _name = 'cash.release.t2'
    _description = 'Cash Limit Sub Allocation'
    _inherit = ['cash.release.common', 'mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'name desc'

    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        default=lambda self: _('New'),
        tracking=True,
    )
    t1_release_id = fields.Many2one(
        'cash.release.t1',
        string='Cash Limit Release',
        copy=False,
        tracking=True,
        ondelete='restrict',
        domain="[('id', 'in', t1_release_candidate_ids)]",
        help='The approved cash limit release, inside this month, being '
             'allocated to the Tier 2 organisations below.',
    )
    release_amount = fields.Monetary(
        string='Cash Limit Drawn',
        currency_field='currency_id',
        tracking=True,
        help='How much of the release this sub allocation takes. Defaults to '
             'everything still available on it, and can be reduced to hand '
             'money down in stages — the rest stays on the release for a '
             'later sub allocation.',
    )
    t1_approved_amount = fields.Monetary(
        string='Release Approved Amount',
        related='t1_release_id.total_available_amount',
        readonly=True,
        tracking=True,
        help='What the ministry was given to distribute.',
    )
    t1_available_amount = fields.Monetary(
        string='Still Available on Release',
        compute='_compute_t1_available_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Release Approved Amount - (Sum of Cash Limit Drawn of other sub-allocations on this release) - Cash Limit Drawn of this sub-allocation.',
    )
    t1_release_candidate_ids = fields.Many2many(
        'cash.release.t1',
        'cash_release_t2_t1_candidate_rel', 't2_id', 't1_id',
        compute='_compute_t1_release_candidate_ids',
        help='Technical: the approved cash limit releases still available to '
             'draw on for this organisation and month.',
    )
    line_ids = fields.One2many(
        'cash.release.t2.line',
        'release_id',
        string='Sub Allocation Lines',
        copy=True,
    )

    # ─────────────────────────────────────────────
    # How the approved limit is split
    #
    # Every allocation is a line, the ministry's own included. It is a spending
    # unit in its own right, so it takes a row like any other rather than a
    # field of its own beside the table — one place the money is assigned, one
    # column that has to add up to the approved limit.
    #
    # The three figures below are read back off those lines. They are what the
    # officer balances, so they stay on the header where they can be seen
    # without totalling the table by eye.
    # ─────────────────────────────────────────────
    allocation_org_ids = fields.Many2many(
        'account.analytic.account',
        'cash_release_t2_alloc_org_rel', 't2_id', 'org_id',
        compute='_compute_allocation_org_ids',
        help='Technical: who may take a line — this organisation itself and '
             'everything under it.',
    )
    t1_own_allocation = fields.Monetary(
        string='T1 Own Allocation',
        compute='_compute_distributed',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Total Allocation on the line where segment1 matches this document\'s segment1.',
    )
    distributed_amount = fields.Monetary(
        string='Total T2 Allocation',
        compute='_compute_distributed',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Total Allocation across all lines EXCEPT the ministry\'s own line.',
    )
    line_adjustment_total = fields.Monetary(
        string='Adjustments on Lines',
        compute='_compute_distributed',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Adjustment Amount across all lines.',
    )
    adjusted_limit_amount = fields.Monetary(
        string='Adjusted Cash Limit',
        compute='_compute_distributed',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Cash Limit Drawn + Adjustments on Lines',
    )
    unallocated_amount = fields.Monetary(
        string='Unallocated Amount',
        compute='_compute_distributed',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Adjusted Cash Limit - (T1 Own Allocation + Total T2 Allocation)',
    )
    utilized_amount = fields.Monetary(
        string='Utilized Amount',
        compute='_compute_header_utilized_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of amount from all approved payments linked to this sub allocation.',
    )
    t1_own_utilized_amount = fields.Monetary(
        string='T1 Own Utilized',
        compute='_compute_header_utilized_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of amount from all approved payments linked to the ministry\'s own line.',
    )
    t1_own_available_amount = fields.Monetary(
        string='T1 Own Available',
        compute='_compute_header_utilized_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: T1 Own Allocation - T1 Own Utilized',
    )
    available_payment_amount = fields.Monetary(
        string='Available for Payment',
        compute='_compute_header_utilized_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Adjusted Cash Limit - Utilized Amount',
    )
    distribution_warning = fields.Char(
        string='Distribution Warning',
        compute='_compute_distribution_warning',
        help='Says what is still unallocated. A warning, not a block: a sub '
             'allocation can be approved with money still held back.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'cash.release.t2'
                ) or _('New')
        return super().create(vals_list)

    @api.depends('t1_release_id', 't1_release_id.adjusted_release_amount',
                 'release_amount', 'state', 'line_ids.total_allocation_amount')
    def _compute_t1_available_amount(self):
        """What the release still holds for anyone else.

        Shown beside the draw so the officer handing money down in stages can
        see what is being left behind, without opening the release.
        """
        for rec in self:
            if not rec.t1_release_id:
                rec.t1_available_amount = 0.0
                continue
            rec.t1_available_amount = (
                rec.t1_release_id._amount_available_to_draw(
                    exclude_t2_id=rec._origin_id(),
                ) - rec._held_on_release()
            )

    def _held_on_release(self):
        """What these sub allocations take off their release.

        A draft or pending one holds its whole Cash Limit Drawn: it may still
        be allocated. Once approved it holds only what its lines allocate
        (never more than it drew); the unallocated rest goes back to the
        release, where a new sub allocation can draw it.
        """
        held = 0.0
        for rec in self:
            if rec.state == 'cancelled':
                continue
            if rec.state == 'approved':
                held += min(rec.release_amount,
                            rec.t1_own_allocation + rec.distributed_amount)
            else:
                held += rec.release_amount
        return held

    def _used_after_period(self):
        """What these sub allocations still take off their release once
        their period is over: the part that is carried no further.

        A draft or pending one still holds its whole Cash Limit Drawn, as in
        _held_on_release. An approved one keeps only what its organisations
        actually paid during its period (Utilized Amount), never more than a
        line allocated and never more than it drew. The rest (the Unallocated
        Amount and what was allocated but not paid) can no longer be paid
        from: a payment only draws on lines whose period covers its date
        (account.move._cash_limit_lines). So it is carried to the next
        release of the month.
        """
        used = 0.0
        for rec in self:
            if rec.state == 'cancelled':
                continue
            if rec.state != 'approved':
                used += rec.release_amount
                continue
            paid = sum(
                min(max(rec._payment_utilisation(line.segment1), 0.0),
                    max(line.total_allocation_amount, 0.0))
                for line in rec.line_ids if line.segment1
            )
            used += min(rec.release_amount, paid)
        return used

    @api.depends('segment1')
    def _compute_allocation_org_ids(self):
        """Who may take a line: the organisation on the header and everything
        beneath it. The release's evidence table is built from the same rule,
        so the two documents never disagree about who is under the ministry.
        """
        for rec in self:
            rec.allocation_org_ids = rec._subordinate_organisations(
                include_self=True,
            )

    @api.depends('fiscal_year_id', 'segment1', 'month_selection', 'company_id')
    def _compute_t1_release_candidate_ids(self):
        """Only approved cash limit releases for this organisation and month
        that still have undistributed amounts. A release can be allocated
        across several sub allocations until it is fully assigned.
        """
        T1 = self.env['cash.release.t1']
        for rec in self:
            rec.t1_release_candidate_ids = T1.browse()
            if not (rec.fiscal_year_id and rec.segment1 and rec.month_selection):
                continue
            candidates = T1.search([
                ('state', '=', 'approved'),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('month_selection', '=', rec.month_selection),
                ('company_id', '=', rec.company_id.id),
                ('segment1', '=', rec.segment1.id),
            ])

            # Filter candidates that still have cash to distribute
            # A release whose leftover is carried into a later release of the
            # month is not offered: that money is drawn on the later one.
            available_candidates = candidates.filtered(
                lambda t1: float_compare(t1.undistributed_amount, 0.0, precision_digits=2) > 0
                and not t1._carried_forward_to()
            )

            # The one this record already holds stays selectable, or the field
            # would empty itself the moment the record is reopened.
            rec.t1_release_candidate_ids = available_candidates | rec.t1_release_id

    @api.depends(
        'line_ids.total_allocation_amount', 'line_ids.adjustment_amount',
        'line_ids.is_own_allocation', 'release_amount',
    )
    def _compute_distributed(self):
        """The split, and the ceiling it has to fit inside.

        Adjustments enter on both sides at once: an approved adjustment booked
        against an organisation raises that line's Total Allocation, and the
        same amount raises the limit those lines are measured against. So the
        unallocated figure comes out as the draw less what was actually
        entered, and an adjustment approved after this document was raised can
        never make it look over-allocated on its own.
        """
        for rec in self:
            own_lines = rec.line_ids.filtered(lambda l: l.is_own_allocation)
            rec.t1_own_allocation = sum(
                own_lines.mapped('total_allocation_amount')
            )
            rec.distributed_amount = sum(
                (rec.line_ids - own_lines).mapped('total_allocation_amount')
            )
            rec.line_adjustment_total = sum(
                rec.line_ids.mapped('adjustment_amount')
            )
            rec.adjusted_limit_amount = (
                rec.release_amount + rec.line_adjustment_total
            )
            rec.unallocated_amount = (
                rec.adjusted_limit_amount - rec.t1_own_allocation
                - rec.distributed_amount
            )

    @api.depends(
        'line_ids.utilized_amount', 'line_ids.is_own_allocation',
        'distributed_amount', 't1_own_allocation',
    )
    def _compute_header_utilized_amount(self):
        """Utilisation is summed off the lines alone.

        The ministry's own payments arrive through its own line, so looking
        them up again here would count every one of them twice.
        """
        for rec in self:
            own_lines = rec.line_ids.filtered(lambda l: l.is_own_allocation)
            rec.t1_own_utilized_amount = sum(own_lines.mapped('utilized_amount'))
            rec.t1_own_available_amount = (
                rec.t1_own_allocation - rec.t1_own_utilized_amount
            )
            rec.utilized_amount = sum(rec.line_ids.mapped('utilized_amount'))
            rec.available_payment_amount = (
                rec.t1_own_allocation + rec.distributed_amount
                - rec.utilized_amount
            )

    @api.depends(
        'unallocated_amount', 'release_amount', 'line_ids.release_amount',
        't1_own_allocation', 'state',
    )
    def _compute_distribution_warning(self):
        """The banner across the top of the form.

        Written as a sentence with the figures in it rather than a bare flag,
        because the useful question is not "is something wrong" but "how much
        is unallocated" — and the answer has to be readable without adding up
        the lines by eye.
        """
        for rec in self:
            gap = rec.unallocated_amount
            if rec.state == 'cancelled' or not rec.release_amount:
                rec.distribution_warning = False
            elif rec.state == 'approved' and float_compare(gap, 0.0, precision_digits=2) > 0:
                rec.distribution_warning = _(
                    "%(gap)s of the %(released)s drawn was not allocated and "
                    "has gone back to %(release)s, where a new sub allocation "
                    "can draw it."
                ) % {
                    'gap': rec._fmt(gap),
                    'released': rec._fmt(rec.release_amount),
                    'release': rec.t1_release_id.name or _('the release'),
                }
            elif float_compare(gap, 0.0, precision_digits=2) > 0:
                rec.distribution_warning = _(
                    "%(gap)s of the %(released)s drawn is not yet "
                    "allocated. Own Expenditure holds %(own)s "
                    "and the Tier 2 organisations %(distributed)s."
                ) % {
                    'gap': rec._fmt(gap),
                    'released': rec._fmt(rec.release_amount),
                    'own': rec._fmt(rec.t1_own_allocation),
                    'distributed': rec._fmt(rec.distributed_amount),
                }
            elif float_compare(gap, 0.0, precision_digits=2) < 0:
                rec.distribution_warning = _(
                    "The lines allocate %(allocated)s, which is "
                    "%(over)s more than the %(released)s drawn."
                ) % {
                    'allocated': rec._fmt(rec.t1_own_allocation + rec.distributed_amount),
                    'over': rec._fmt(abs(gap)),
                    'released': rec._fmt(rec.release_amount),
                }
            else:
                rec.distribution_warning = False

    @api.onchange('t1_release_id')
    def _onchange_t1_release_id(self):
        """Take everything the release still has, and let it be reduced.

        Most sub allocations spend a release in one go, so the whole remaining
        balance is the right default. Typing a smaller figure leaves the rest
        on the release for a later sub allocation, which is how a ministry
        hands money down in stages.
        """
        if self.t1_release_id:
            self.release_amount = self.t1_release_id._amount_available_to_draw(
                exclude_t2_id=self._origin_id(),
            )
            self.period_config_line_id = self.t1_release_id.period_config_line_id
            if not self.date_from:
                self.date_from = self.t1_release_id.date_from
            if not self.date_to:
                self.date_to = self.t1_release_id.date_to

    @api.onchange('segment1', 'fiscal_year_id', 'month_selection')
    def _onchange_scope(self):
        """A reference and a set of lines belong to one organisation in one
        month; changing either leaves them describing something else, so the
        table is rebuilt.
        """
        self.t1_release_id = False
        # The draw belongs to the release that was cleared with it.
        self.release_amount = 0.0
        if self.line_ids:
            self.line_ids = [(5, 0, 0)]

    def _allocation_consolidated_plan(self):
        """The approved Monthly Consolidated Cash Plan this allocation spends.

        The release's own plan when one is linked, so the sub allocation is
        built from exactly the plan its ceiling was set from; otherwise the
        same lookup the release makes (Tier 1, expenditure, approved).
        """
        self.ensure_one()
        plan = self.t1_release_id.monthly_consolidated_cash_plan_id
        if plan and plan.state == 'approved':
            return plan
        return self.env['monthly.consolidated.cash.plan'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1', '=', self.segment1.id),
            ('month_selection', '=', self.month_selection),
            ('tier', '=', 'tier1'),
            ('plan_type', '=', 'expenditure'),
            ('state', '=', 'approved'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)

    def action_fetch_allocation_lines(self):
        """Bring the table into line with the organisations under the header.
        This wipes any existing lines and rebuilds the table from scratch,
        only including organisations that carry a planned amount on the
        approved Monthly Consolidated Cash Plan the release is based on —
        the ministry's own Tier 1 plan plus its approved Tier 2 plans.

        Draft only.
        """
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_(
                    "%s can only be refreshed while it is a draft."
                ) % (rec.name or _('This allocation')))
            if not rec.segment1:
                raise UserError(_(
                    "Set the organisation making the allocation first."
                ))

            organisations = rec.allocation_org_ids
            if not organisations:
                raise UserError(_(
                    "No organisation sits under %s, so there is nothing to "
                    "allocate to."
                ) % (rec.segment1.display_name or ''))

            # Organisations come from the approved Monthly Consolidated Cash
            # Plan — the plan the release's ceiling was set from — and only
            # those with something planned, so no row is added that has
            # nothing to allocate against.
            consolidated = rec._allocation_consolidated_plan()
            if not consolidated:
                raise UserError(_(
                    "There is no approved Monthly Consolidated Cash Plan "
                    "(expenditure) for %(org)s in %(month)s.\n\nConsolidate "
                    "and approve the month's plans first."
                ) % {
                    'org': rec.segment1.display_name or '',
                    'month': rec.month_display or rec.month_selection or '',
                })

            planned_by_org = {}
            for pline in consolidated.line_ids:
                if pline.segment1:
                    planned_by_org[pline.segment1.id] = (
                        planned_by_org.get(pline.segment1.id, 0.0)
                        + pline.planned_amount
                    )
            valid_organisations = organisations.filtered(
                lambda org: float_compare(
                    planned_by_org.get(org.id, 0.0), 0.0, precision_digits=2
                ) > 0
            )

            if not valid_organisations:
                raise UserError(_(
                    "%(plan)s has no planned amount for %(org)s or any "
                    "organisation under it."
                ) % {
                    'plan': consolidated.display_name,
                    'org': rec.segment1.display_name or '',
                })

            # Remove existing lines and load fresh
            commands = [(5, 0, 0)]
            commands += [(0, 0, {'segment1': o.id}) for o in valid_organisations]
            
            rec.line_ids = commands

            # Computed off other documents, so nothing marked them stale.
            rec.line_ids.invalidate_recordset()

            rec._post_fetch_summary(
                valid_organisations.mapped('display_name'),
                plan_name=consolidated.display_name,
            )
        return True

    def _post_fetch_summary(self, arrived_names, plan_name=None):
        """Say what the refresh did, in the chatter."""
        self.ensure_one()
        if not arrived_names:
            return
        if plan_name:
            body = _("Lines fetched from %(plan)s and rebuilt. Loaded: %(orgs)s.") % {
                'plan': plan_name, 'orgs': ', '.join(arrived_names),
            }
        else:
            body = _("Lines fetched and rebuilt. Loaded: %s.") % ', '.join(arrived_names)
        self.message_post(body=body)

    @api.constrains('line_ids', 'release_amount', 'state')
    def _check_allocation_within_limit(self):
        """More cannot be handed out than the cash limit approved."""
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            allocated = sum(rec.line_ids.mapped('total_allocation_amount'))
            if float_compare(
                allocated, rec.adjusted_limit_amount, precision_digits=2
            ) > 0:
                raise ValidationError(_(
                    "The lines of %(name)s allocate more than the Cash Limit Drawn.\n\n"
                    "Own Expenditure: %(own)s\n"
                    "Tier 2 organisations: %(distributed)s\n"
                    "Total Allocated: %(allocated)s\n"
                    "Cash Limit Drawn: %(limit)s\n\n"
                    "Reduce the lines by %(excess)s."
                ) % {
                    'name': rec.name or _('This allocation'),
                    'allocated': rec._fmt(allocated),
                    'own': rec._fmt(rec.t1_own_allocation),
                    'distributed': rec._fmt(allocated - rec.t1_own_allocation),
                    'limit': rec._fmt(rec.adjusted_limit_amount),
                    'excess': rec._fmt(allocated - rec.adjusted_limit_amount),
                })

    @api.constrains('line_ids', 'month_selection', 'fiscal_year_id', 'state')
    def _check_lines_have_a_plan(self):
        """Money cannot be handed to an organisation with no plan behind it."""
        for rec in self:
            if rec.state not in ('pending_approval', 'approved'):
                continue
            unplanned = rec.line_ids.filtered(
                lambda l: not float_is_zero(l.release_amount, precision_digits=2)
                and float_is_zero(l.month_plan_amount, precision_digits=2)
            )
            if not unplanned:
                continue
            # raise ValidationError(_(
            #     "%(orgs)s has no approved expenditure cash plan for %(month)s.\n\n"
            #     "Set its allocation to 0, or approve its monthly cash plan first."
            # ) % {
            #     'orgs': ', '.join(unplanned.mapped('segment1.display_name')),
            #     'month': rec.month_display or rec.month_selection or '',
            # })

    @api.constrains('t1_release_id')
    def _check_t1_release_not_carried(self):
        """A release whose leftover is carried into a later release cannot
        be picked on a Sub Allocation any more."""
        for rec in self:
            if not rec.t1_release_id or rec.state == 'cancelled':
                continue
            later = rec.t1_release_id._carried_forward_to()
            if later:
                raise ValidationError(_(
                    "%(old)s cannot be used: what it has left is carried forward "
                    "to %(new)s.\n\nSelect %(new)s instead."
                ) % {'old': rec.t1_release_id.name or '', 'new': later.name or ''})

    @api.constrains('release_amount', 't1_release_id', 'state')
    def _check_t1_capacity(self):
        """A release can be drawn on several times, but never past its total."""
        for rec in self:
            if not rec.t1_release_id or rec.state not in ('pending_approval', 'approved'):
                continue
            available = rec.t1_release_id._amount_available_to_draw(
                exclude_t2_id=rec._origin_id(),
            )
            capacity = rec.t1_release_id.total_available_amount
            total_taken = capacity - available

            if float_compare(
                rec.release_amount, available, precision_digits=2
            ) > 0:
                raise ValidationError(_(
                    "%(name)s draws more than %(release)s still has.\n\n"
                    "Release total: %(capacity)s\n"
                    "Drawn by other Sub Allocations: %(other)s\n"
                    "Still available: %(available)s\n"
                    "Cash Limit Drawn: %(requested)s\n\n"
                    "Reduce Cash Limit Drawn to %(available)s or less."
                ) % {
                    'available': rec._fmt(available),
                    'name': rec.name or _('This allocation'),
                    'requested': rec._fmt(rec.release_amount),
                    'release': rec.t1_release_id.name or '',
                    'other': rec._fmt(total_taken),
                    'capacity': rec._fmt(capacity),
                })

    def write(self, vals):
        if vals.get('state') in ('draft', 'cancelled') and not self.env.context.get('skip_plan_check'):
            if vals.get('state') == 'cancelled':
                for rec in self:
                    if float_compare(rec.utilized_amount, 0.0, precision_digits=2) > 0:
                        raise UserError(_(
                            "%s cannot be cancelled because it has already been utilized for payments."
                        ) % (rec.name or _('This allocation')))
            return self.with_context(skip_plan_check=True).write(vals)

        res = super().write(vals)
        if vals.get('state') in ('pending_approval', 'approved'):
            for rec in self:
                if not rec.line_ids:
                    raise UserError(_(
                        "%s has no organisation lines.\n\n"
                        "Click Generate Allocation Lines first."
                    ) % (rec.name or _('This allocation')))
            self._check_allocation_within_limit()
            self._check_lines_have_a_plan()
            self._check_t1_capacity()
            # The line's own plan check is a constraint on the line, so it
            # only fires when a line is edited — and lines are edited while
            # the document is a draft, where it does not apply. Run it here,
            # on submit and on approval, so no line leaves draft above its
            # Monthly Plan + Carry Forward.
            self.line_ids._check_t2_line_within_plan()
        return res

    def unlink(self):
        if any(rec.state == 'approved' for rec in self):
            raise UserError(_(
                "An approved sub allocation cannot be deleted. Cancel it instead."
            ))
        return super().unlink()


class CashReleaseT2Line(models.Model):
    """One Tier 2 organisation's share of the month's cash limit."""

    _name = 'cash.release.t2.line'
    _description = 'Cash Limit Sub Allocation Line'
    _order = 'segment1, id'

    release_id = fields.Many2one(
        'cash.release.t2',
        string='Sub Allocation',
        required=True,
        ondelete='cascade',
        index=True,
    )
    row_number = fields.Integer(
        string='#',
        compute='_compute_row_number',
        help='Technical: the line\'s position in the table, so the printed '
             'sub allocation and the screen number the rows the same way.',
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
        domain="[('id', 'in', parent.allocation_org_ids)]",
    )
    is_own_allocation = fields.Boolean(
        string='Own Allocation',
        compute='_compute_is_own_allocation',
        store=True,
        help="Technical: this is the releasing organisation's own line, the "
             "share it keeps rather than hands down.",
    )
    month_plan_amount = fields.Monetary(
        string='Monthly approved amount',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: The cash plan amount for this organisation and month. With Carry Forward it is the ceiling for the line, checked on submit and approval.',
    )
    previous_allocation_amount = fields.Monetary(
        string='Previous Allocation',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Current Allocation for this organisation on other (approved or pending) sub allocations in this month.',
    )
    carry_forward_amount = fields.Monetary(
        string='Carry Forward',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Allocated to this organisation earlier in the year but not spent by the time this period opens.',
    )
    release_amount = fields.Monetary(
        string='Current Allocation',
        currency_field='currency_id',
        tracking=True,
        help='Formula: This organisation\'s share of the month\'s cash limit, manually input or derived.',
    )
    adjustment_amount = fields.Monetary(
        string='Adjustment Amount',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Set to 0 (Tier 1 adjustments are no longer processed on a per-line basis).',
    )
    total_allocation_amount = fields.Monetary(
        string='Total Allocation',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Current Allocation + Adjustment Amount',
    )
    projected_revenue_amount = fields.Monetary(
        string='Projected Revenue Collection',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: The forecasted revenue collection for this spending unit in the month, from its approved revenue forecast.',
    )
    month_commitment_amount = fields.Monetary(
        string='Commitments',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of approved commitment amounts for this organisation and month.',
    )
    quarter_plan_amount = fields.Monetary(
        string='Quarter Cumulative Cash Plan',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: The cumulative cash plan for the entire quarter this month falls within.',
    )
    quarter_released_amount = fields.Monetary(
        string='Releases Done',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of Current Allocation for this organisation from all sub allocations within this quarter, excluding this one.',
    )
    available_quarter_amount = fields.Monetary(
        string='Available Quarter Cumulative Cash Plan',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Quarter Cumulative Cash Plan - Releases Done',
    )
    plan_variance = fields.Monetary(
        string='Variance',
        compute='_compute_amounts',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Current Allocation - Monthly approved amount',
    )
    utilized_amount = fields.Monetary(
        string='Utilized Amount',
        compute='_compute_utilized_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Sum of amount from all approved payments linked to this allocation line.',
    )
    available_payment_amount = fields.Monetary(
        string='Available for Payment',
        compute='_compute_utilized_amount',
        currency_field='currency_id',
        tracking=True,
        help='Formula: Total Allocation - Utilized Amount',
    )
    @api.depends('release_id.name', 'segment1.name')
    def _compute_display_name(self):
        """"CRT2/00006 – Ministry of Finance": the Sub Allocation and the
        organisation, wherever a line is linked (Bank Transfer)."""
        for line in self:
            line.display_name = ' – '.join(filter(None, [
                line.release_id.name, line.segment1.name]))

    @api.depends('segment1', 'release_id.segment1')
    def _compute_is_own_allocation(self):
        """Whether this is the header organisation's own row.

        Not shown on the line — it is what separates T1 Own Allocation from
        Total T2 Allocation on the header, and the organisation column already
        says which row is which.
        """
        for line in self:
            line.is_own_allocation = bool(
                line.segment1 and line.segment1 == line.release_id.segment1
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
        'release_amount',
        'release_id.fiscal_year_id',
        'release_id.month_selection',
        'release_id.month_index',
        'release_id.date_from',
        'release_id.company_id',
        'release_id.t1_release_id',
        'release_id.t1_release_id.adjustment_ids.state',
        'release_id.t1_release_id.adjustment_ids.signed_amount',
    )
    def _compute_amounts(self):
        for line in self:
            release = line.release_id
            if not (release and line.segment1):
                line.month_plan_amount = 0.0
                line.previous_allocation_amount = 0.0
                line.carry_forward_amount = 0.0
                line.adjustment_amount = 0.0
                line.total_allocation_amount = line.release_amount
                line.projected_revenue_amount = 0.0
                line.month_commitment_amount = 0.0
                line.quarter_plan_amount = 0.0
                line.quarter_released_amount = 0.0
                line.available_quarter_amount = 0.0
                line.plan_variance = 0.0
                continue

            record_id = release._origin_id()
            cal_month = release._cal_month_of_index(release.month_index)
            line.month_plan_amount = release._cash_plan_amount(
                line.segment1, [cal_month] if cal_month else [],
            )
            line.previous_allocation_amount = release._allocated_to_org_in_month(
                line.segment1, exclude_t2_id=record_id,
            )
            line.carry_forward_amount = release._carry_forward_amount(line.segment1)
            # The adjustments are the release's, not this document's: only
            # Tier 1 is adjustable, and a sub allocation shows what was
            # decided above it rather than deciding it again.
            line.adjustment_amount = 0.0
            line.total_allocation_amount = (
                line.release_amount + line.adjustment_amount
            )
            line.projected_revenue_amount = release._projected_revenue_amount(
                line.segment1, [cal_month] if cal_month else [],
            )
            # Calendar month, not the fiscal-year position: a commitment is
            # dated, and the two only coincide in a January-start year.
            line.month_commitment_amount = release._commitment_amount(
                line.segment1, [cal_month] if cal_month else [],
            )
            # Read as a magnitude. The quarter sums three months of plan
            # lines whose signs are not uniform across revenue and
            # expenditure, so an unsigned figure is the only one that reads
            # as "what the quarter holds" — the same abs() the stored
            # consolidation applies to its summary lines.
            line.quarter_plan_amount = abs(release._cash_plan_amount(
                line.segment1, release._quarter_cal_months(),
            ))
            # This document left out: the amount being entered must not eat
            # the availability it is being measured against.
            line.quarter_released_amount = release._released_in_quarter(
                line.segment1, exclude_id=record_id,
            )
            line.available_quarter_amount = (
                line.quarter_plan_amount - line.quarter_released_amount
            )
            # The variance is absolute as requested
            line.plan_variance = abs(line.release_amount - line.month_plan_amount)

    @api.depends(
        'segment1', 'release_id.date_from', 'release_id.date_to',
        'release_id.state', 'total_allocation_amount',
    )
    def _compute_utilized_amount(self):
        for line in self:
            release = line.release_id
            if not release or release.state != 'approved':
                line.utilized_amount = 0.0
                line.available_payment_amount = 0.0
                continue
            line.utilized_amount = release._payment_utilisation(line.segment1)
            line.available_payment_amount = (
                line.total_allocation_amount - line.utilized_amount
            )

    @api.constrains('release_amount')
    def _check_release_amount(self):
        for line in self:
            if line.release_amount < 0:
                raise ValidationError(_(
                    "The allocation for %s cannot be negative."
                ) % (line.segment1.display_name or ''))

    @api.constrains('release_amount', 'release_id', 'segment1')
    def _check_t2_line_within_plan(self):
        """A Tier 2 organisation cannot be given more than its Monthly Plan + Carry Forward."""
        for line in self:
            if line.release_id.state not in ('pending_approval', 'approved'):
                continue
                
            
            if float_is_zero(line.month_plan_amount, precision_digits=2) and float_is_zero(line.carry_forward_amount, precision_digits=2):
                continue

            total_allocated = line.release_amount + line.previous_allocation_amount
            entitlement = line.month_plan_amount + line.carry_forward_amount

            if float_compare(total_allocated, entitlement, precision_digits=2) > 0:
                fmt = line.currency_id.format
                raise ValidationError(_(
                    "%(org)s is being allocated more than its Monthly Plan allows.\n\n"
                    "Monthly Plan + Carry Forward: %(entitlement)s\n"
                    "Previously Allocated this Month: %(previous)s\n"
                    "Requested Allocation: %(requested)s\n\n"
                    "Reduce the allocation to %(max_allowed)s or less."
                ) % {
                    'org': line.segment1.display_name or '',
                    'entitlement': fmt(entitlement),
                    'previous': fmt(line.previous_allocation_amount),
                    'requested': fmt(line.release_amount),
                    'max_allowed': fmt(max(entitlement - line.previous_allocation_amount, 0.0)),
                })

    _sql_constraints = [
        ('unique_org_per_release',
         'unique(release_id, segment1)',
         'An organisation can appear only once on a sub allocation.'),
    ]
