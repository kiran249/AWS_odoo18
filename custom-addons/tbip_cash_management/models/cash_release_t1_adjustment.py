import calendar
import json
 
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare
 
 
class CashReleaseT1Adjustment(models.Model):
    """An increase or decrease to an approved T1 cash release.
 
    Laid out like the Cash Limit Adjustment it stands beside — fiscal year,
    organisation and month first, then the release being adjusted, with the
    balances on the right — so the two screens read the same way. What differs
    is underneath: this one adjusts a T1 release, and the T2 distribution then
    spreads the adjusted amount.
 
    Adjustments exist at Tier 1 only, and deliberately so. Tier 1 is where
    money enters the release chain; Tier 2 only spreads what Tier 1 gave it,
    so adjusting a T2 release would mean changing a total that is defined by
    the document above it.
    """
 
    _name = 'cash.release.t1.adjustment'
    _description = 'T1 Cash Release Adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'name desc'
 
    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        default=lambda self: _('New'),
        tracking=True,
    )
 
    # ─────────────────────────────────────────────
    # What is being adjusted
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
    month_index = fields.Integer(
        string='Month (FY Position)',
        compute='_compute_month_display',
        store=True,
    )
    monthly_consolidated_cash_plan_id = fields.Many2one(
        'monthly.consolidated.cash.plan',
        string='Consolidated Cash Plan',
        store=True,
        required=True,
        readonly=True,
        help='Resolved from the fiscal year, organisation and month.',
    )
    monthly_cash_plan_id = fields.Many2one(
        'monthly.cash.plan',
        string='Monthly Cash Plan',
        store=True,
        readonly=True,
        help='Resolved from the fiscal year, organisation and month.',
    )
    monthly_planned_amount = fields.Monetary(
        string='Monthly Plan Amount',
        compute='_compute_balances',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Total amount planned for this organisation and month in the approved monthly cash plan.',
    )
    release_id = fields.Many2one(
        'cash.release.t1',
        string='Cash Release',
        required=True,
        ondelete='restrict',
        index=True,
        tracking=True,
        domain="[('id', 'in', release_candidate_ids)]",
    )
    release_candidate_ids = fields.Many2many(
        'cash.release.t1',
        'cash_release_t1_adjustment_candidate_rel', 'adjustment_id', 'release_id',
        compute='_compute_release_candidate_ids',
        help='Technical: the approved T1 releases for this organisation and '
             'month.',
    )
 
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
 
    # ─────────────────────────────────────────────
    # The adjustment itself
    # ─────────────────────────────────────────────
    adjustment_requested_date = fields.Date(
        string='Adjustment Requested Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    adjustment_type = fields.Selection([
        ('increase', 'Increase'),
        ('decrease', 'Decrease'),
    ], string='Adjustment Type', required=True, default='increase',
        tracking=True)
    adjustment_amount = fields.Monetary(
        string='Adjustment Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: A positive amount representing the absolute value of the adjustment (Adjustment Type determines increase or decrease).',
    )
    justification = fields.Text(
        string='Justification',
        required=True,
        tracking=True,
    )
 
    # ─────────────────────────────────────────────
    # Balances
    #
    # Stored, and they stop moving once the adjustment is approved. An
    # approved adjustment records a decision taken against the numbers as they
    # stood; letting them drift afterwards would rewrite history every time a
    # later adjustment landed.
    # ─────────────────────────────────────────────
    original_available_balance = fields.Monetary(
        string='Current Release Amount',
        compute='_compute_balances',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Amount + Sum of Signed Amount from all prior approved adjustments.',
    )
    unreleased_amount = fields.Monetary(
        string='Unreleased Amount',
        compute='_compute_balances',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Monthly Plan Amount - (Amount + Total Adjustment) - other releases against plan',
    )
    current_available_balance = fields.Monetary(
        string='New Release Amount',
        compute='_compute_balances',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Current Release Amount +/- Adjustment Amount',
    )
    signed_amount = fields.Monetary(
        string='Signed Amount',
        compute='_compute_signed_amount',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Formula: Adjustment Amount (if increase) OR -Adjustment Amount (if decrease).',
    )
 
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)
    active = fields.Boolean(default=True)
 
    # ─────────────────────────────────────────────
    # Identity
    # ─────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'cash.release.t1.adjustment'
                ) or _('New')
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)

        # An approved adjustment changes the release's Adjusted Release
        # Amount, and _other_releases_for_plan_amount sums exactly that, so
        # every other release on the same monthly cash plan now has stale
        # stored Previous Releases and Unreleased Amount.
        if {'state', 'adjustment_amount', 'adjustment_type'} & set(vals):
            self.mapped('release_id')._recompute_plan_siblings()

        # Business Validation on State Transition
        if vals.get('state') in ('pending_approval', 'approved'):
            self._validate_adjustment()

        return res

    @api.model
    def _get_month_selection(self):
        """See monthly.cash.plan._get_month_selection for why this must always
        return all twelve months regardless of context."""
        return [(str(m), calendar.month_name[m]) for m in range(1, 13)]
 
    @api.depends('fiscal_year_id', 'month_selection')
    def _compute_month_display(self):
        for rec in self:
            fy = rec.fiscal_year_id
            if not (fy and fy.date_from and rec.month_selection):
                rec.month_display = ''
                rec.month_index = 0
                continue
            cal_month = int(rec.month_selection)
            fy_start = fy.date_from.month
            cal_year = (
                fy.date_from.year if cal_month >= fy_start
                else fy.date_from.year + 1
            )
            rec.month_display = '%s %s' % (
                calendar.month_name[cal_month], cal_year,
            )
            rec.month_index = ((cal_month - fy_start) % 12) + 1
 
    @api.depends('segment1')
    def _compute_segment1_domain(self):
        """Tier 1 organisations only — a Tier 2 release is not adjustable."""
        for rec in self:
            rec.segment1_domain = json.dumps([
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
                ('tier_type_id.tier', '=', '1'),
            ])
 
    @api.depends('fiscal_year_id', 'segment1', 'month_selection', 'company_id')
    def _compute_release_candidate_ids(self):
        T1 = self.env['cash.release.t1']
        for rec in self:
            rec.release_candidate_ids = T1.browse()
            if not (rec.fiscal_year_id and rec.segment1 and rec.month_selection):
                continue
            rec.release_candidate_ids = T1.search([
                ('state', '=', 'approved'),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('segment1', '=', rec.segment1.id),
                ('month_selection', '=', rec.month_selection),
                ('company_id', '=', rec.company_id.id),
            ])
 
    @api.onchange('fiscal_year_id', 'segment1', 'month_selection')
    def _onchange_resolve_scope(self):
        """Resolve the monthly consolidated cash plan, and the release when only one
        approved release exists for the period — the ordinary case."""
        self.monthly_consolidated_cash_plan_id = False
        self.monthly_cash_plan_id = False
        self.release_id = False
        if not (self.fiscal_year_id and self.segment1 and self.month_selection):
            return
        consolidated_plan = self.env['monthly.consolidated.cash.plan'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1', '=', self.segment1.id),
            ('month_selection', '=', self.month_selection),
            ('tier', '=', 'tier1'),
            ('plan_type', '=', 'expenditure'),
            ('state', '=', 'approved'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        self.monthly_consolidated_cash_plan_id = consolidated_plan

        candidates = self.release_candidate_ids
        if len(candidates) == 1:
            self.release_id = candidates

        if not consolidated_plan:
            return {
                'warning': {
                    'title': _("No Approved Consolidated Cash Plan"),
                    'message': _(
                        "No approved Monthly Consolidated Cash Plan found for %(org)s in %(month)s.\n\n"
                        "A Tier 1 Cash Release Adjustment strictly requires an approved Monthly Consolidated Cash Plan."
                    ) % {
                        'org': self.segment1.display_name or self.segment1.name or '',
                        'month': self.month_display or self.month_selection or '',
                    }
                }
            }
 
    @api.depends('adjustment_type', 'adjustment_amount')
    def _compute_signed_amount(self):
        for rec in self:
            amount = abs(rec.adjustment_amount)
            rec.signed_amount = (
                amount if rec.adjustment_type == 'increase' else -amount
            )
 
    @api.depends(
        'release_id',
        'release_id.release_amount',
        'release_id.total_adjustment_amount',
        # released_to_t2_amount is deliberately not depended on: nothing here
        # reads it, and it is a non-stored compute backed by a search that no
        # dependency reaches, so listing it only invited a stored field to be
        # rebuilt off a figure that may itself be stale.
        'monthly_consolidated_cash_plan_id',
        'segment1',
        'adjustment_type',
        'adjustment_amount',
        'state',
    )
    def _compute_balances(self):
        """The balances this adjustment was judged against.

        Frozen once the adjustment is decided. An approved row records what
        the numbers were when someone signed it off, and later activity on the
        release must not rewrite that.

        Freezing cannot be done by skipping the record. These fields are
        stored computes, and Odoo fills a stored field the compute did not
        assign with null rather than leaving it alone — so simply passing over
        an approved row zeroed the very figures it was trying to keep. That
        happened whenever anything in the depends moved: approving a second
        adjustment against the release, or approving a sub allocation against
        it, wiped the first one's record. The stored values are therefore read
        straight back from the table and reassigned.
        """
        self._restore_frozen_balances()
        for rec in self - self._frozen_balance_records():
            release = rec.release_id
            if not release:
                rec.monthly_planned_amount = 0.0
                rec.original_available_balance = 0.0
                rec.unreleased_amount = 0.0
                rec.current_available_balance = 0.0
                continue
 
            # Matching the plan ceiling of the release.
            rec.monthly_planned_amount = release.monthly_planned_amount
 
            # This adjustment's own effect is excluded — it is what the
            # balance is being compared against.
            approved_others = sum(
                release.adjustment_ids.filtered(
                    lambda a: a.state == 'approved' and a.id != rec._origin.id
                ).mapped('signed_amount')
            )
            released = release.release_amount + approved_others
 
            rec.original_available_balance = released
            # What the month has left has to account for every release drawing
            # on the plan, not only this one. Otherwise an increase measured
            # against this release alone can carry the month past its plan —
            # and the release's own plan check does not re-run on approval of
            # an adjustment, so nothing downstream would catch it.
            #
            # Through the same helper the guard calls, so the figure on screen
            # and the figure enforced cannot drift apart.
            rec.unreleased_amount = rec._live_unreleased_amount()
 
            amount = abs(rec.adjustment_amount)
            rec.current_available_balance = (
                rec.original_available_balance + amount
                if rec.adjustment_type == 'increase'
                else rec.original_available_balance - amount
            )

    def _live_unreleased_amount(self):
        """What the month still has room for, read fresh.

        The same arithmetic _compute_balances stores, minus the storage: this
        adjustment's own effect excluded, every other approved adjustment on
        the release counted, and every other live release drawing on the same
        monthly cash plan taken off.
        """
        self.ensure_one()
        release = self.release_id
        if not release:
            return 0.0
        planned = release.monthly_planned_amount
        approved_others = sum(
            release.adjustment_ids.filtered(
                lambda a: a.state == 'approved' and a.id != self._origin.id
            ).mapped('signed_amount')
        )
        return (
            planned - (release.release_amount + approved_others)
            - release._other_releases_for_plan_amount()
        )

    FROZEN_BALANCE_FIELDS = (
        'monthly_planned_amount', 'original_available_balance',
        'unreleased_amount', 'current_available_balance',
    )

    def _frozen_balance_records(self):
        """The rows whose balances are history and must not move."""
        return self.filtered(
            lambda r: r.state in ('approved', 'cancelled') and r._origin.id
        )

    def _restore_frozen_balances(self):
        """Put the stored balances back on decided rows.

        Read with SQL rather than through the ORM on purpose: the recompute
        that called us has already dropped these fields from the cache, so
        asking the ORM for them would only ask us again.
        """
        frozen = self._frozen_balance_records()
        if not frozen:
            return
        columns = ', '.join(self.FROZEN_BALANCE_FIELDS)
        self.env.cr.execute(
            'SELECT id, %s FROM %s WHERE id IN %%s' % (columns, self._table),
            (tuple(frozen._origin.ids),),
        )
        stored = {row[0]: row[1:] for row in self.env.cr.fetchall()}
        for rec in frozen:
            values = stored.get(rec._origin.id)
            for name, value in zip(
                self.FROZEN_BALANCE_FIELDS, values or (0.0,) * 4,
            ):
                rec[name] = value or 0.0
 
    # ─────────────────────────────────────────────
    # Rules
    # ─────────────────────────────────────────────
    def _validate_adjustment(self):
        """Checked on submission and again on approval rather than as a plain
        constraint: an approved adjustment must stay valid as a record even
        after later activity moves the figures underneath it."""
        for rec in self:
            if rec.release_id.state != 'approved':
                raise ValidationError(_(
                    "%s is not approved, so it cannot be adjusted."
                ) % (rec.release_id.name or _('That release')))
 
            if float_compare(rec.adjustment_amount, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_(
                    "Adjustment Amount must be greater than zero. Use the "
                    "Adjustment Type to decrease a release."
                ))
 
            if rec.adjustment_type == 'decrease':
                # Measured against every sub allocation that is not
                # cancelled, not against the approved ones alone. A draft or
                # pending sub allocation is already holding its draw, and
                # cutting the release under it leaves that document drawing
                # money the release no longer has — with nothing to catch it,
                # because _check_t1_capacity sits on the sub allocation's own
                # fields and does not re-run when the release moves. The same
                # floor _check_minimum_release_amount uses.
                drawn = rec.release_id._amount_drawn()
                if float_compare(
                    rec.current_available_balance, drawn, precision_digits=2
                ) < 0:
                    raise ValidationError(_(
                        "The total release amount cannot drop below what the "
                        "sub allocations drawn against it are holding.\n\n"
                        "Already Drawn by Sub Allocations: %(drawn).2f\n"
                        "Of Which Reached Tier 2: %(distributed).2f\n"
                        "Requested New Release Total: %(new_total).2f\n\n"
                        "Cancel or reduce the Tier 2 release first."
                    ) % {
                        'drawn': drawn,
                        'distributed': rec.release_id.released_to_t2_amount,
                        'new_total': rec.current_available_balance,
                    })
 
            if rec.adjustment_type == 'increase':
                if not rec.release_id.monthly_consolidated_cash_plan_id:
                    raise ValidationError(_(
                        "Cannot increase release amount because no approved Monthly Consolidated Cash Plan "
                        "exists for %(org)s in %(month)s."
                    ) % {
                        'org': rec.segment1.display_name or '',
                        'month': rec.month_display or rec.month_selection,
                    })
                # Recomputed here rather than read off the stored field.
                # unreleased_amount is stored and partly derived from a search
                # over the other releases on the plan, which no @api.depends
                # reaches, so a draft adjustment raised before another release
                # was approved carried a figure showing headroom that had
                # since been taken — and this is the guard that headroom
                # exists to enforce.
                unreleased = rec._live_unreleased_amount()
                if float_compare(
                    rec.adjustment_amount, unreleased, precision_digits=2
                ) > 0:
                    raise ValidationError(_(
                        "Adjustment amount cannot exceed the unreleased balance of "
                        "the monthly cash plan.\n\nRequested: %(amount).2f\n"
                        "Unreleased: %(unreleased).2f"
                    ) % {
                        'amount': rec.adjustment_amount,
                        'unreleased': unreleased,
                    })
 
    @api.constrains('monthly_consolidated_cash_plan_id')
    def _check_monthly_consolidated_cash_plan_required(self):
        for rec in self:
            if not rec.monthly_consolidated_cash_plan_id:
                raise ValidationError(_(
                    "Consolidated Cash Plan is mandatory. An approved Monthly Consolidated Cash Plan "
                    "is required for %(org)s in %(month)s."
                ) % {
                    'org': rec.segment1.display_name or rec.segment1.name or '',
                    'month': rec.month_display or rec.month_selection or '',
                })

    @api.constrains('adjustment_amount', 'adjustment_type', 'state')
    def _check_draft_adjustment(self):
        """Validates adjustment figures when pending approval or approved."""
        self.filtered(
            lambda r: r.state in ('pending_approval', 'approved')
        )._validate_adjustment()
 
    # ─────────────────────────────────────────────
    # Workflow
    # ─────────────────────────────────────────────
    def action_submit(self):
        self._validate_adjustment()
        self.write({'state': 'pending_approval'})
 
    def action_approve(self):
        self._validate_adjustment()
        for rec in self:
            rec.write({'state': 'approved'})
            rec.message_post(body=_(
                "%(type)s of %(amount).2f approved against %(release)s."
            ) % {
                'type': dict(self._fields['adjustment_type'].selection).get(
                    rec.adjustment_type, rec.adjustment_type
                ),
                'amount': rec.adjustment_amount,
                'release': rec.release_id.name or '',
            })
 
    def action_cancel(self):
        self.write({'state': 'cancelled'})
 
    def action_draft(self):
        self.write({'state': 'draft'})
 
    def unlink(self):
        if any(rec.state == 'approved' for rec in self):
            raise UserError(_(
                "An approved adjustment cannot be deleted — it has already "
                "changed a release. Cancel it instead."
            ))
        return super().unlink()