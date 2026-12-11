from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved", "confirmed", "assigned"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state'][2]"
    _tier_validation_manual_config = False

    move_history_ids = fields.One2many('history.move', 'stock_picking_id', string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

    state = fields.Selection(
        selection_add=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
            ('waiting', 'Waiting Another Operation'),
            ('confirmed', 'Waiting'),
            ('assigned', 'Ready'),
            ('done', 'Done'),
            ('cancel', 'Cancelled'),
        ],
        ondelete={
            'pending_approval': 'cascade',
            'approved': 'cascade',
            'rejected': 'cascade',
        },
    )

    is_internal_transfer = fields.Boolean(
        compute='_compute_is_internal_transfer', store=True
    )

    # True while the receipt is mid-approval — hides normal stock buttons
    # until the picking reaches 'approved' or beyond.
    hide_until_approved = fields.Boolean(compute='_compute_hide_until_approved')

    is_receipt = fields.Boolean(compute='_compute_is_receipt', store=True)

    @api.depends('picking_type_id', 'picking_type_id.code')
    def _compute_is_receipt(self):
        for rec in self:
            rec.is_receipt = rec.picking_type_id.code == 'incoming'

    @api.depends('picking_type_id', 'picking_type_id.code')
    def _compute_is_internal_transfer(self):
        for rec in self:
            rec.is_internal_transfer = rec.picking_type_id.code == 'internal'

    @api.depends('is_internal_transfer', 'picking_type_id.code', 'state')
    def _compute_hide_until_approved(self):
        for rec in self:
            # For internal transfers: hide while draft/pending/rejected
            # For receipts: hide while pending_approval/rejected only
            #   (in 'assigned'/Ready the Request Approval button is shown;
            #    in 'approved' the normal validate button must appear)
            is_receipt = rec.picking_type_id.code == 'incoming'
            is_internal = rec.is_internal_transfer

            if is_receipt:
                # Hide normal stock buttons only while mid-approval
                rec.hide_until_approved = rec.state in ('pending_approval', 'rejected')
            elif is_internal:
                rec.hide_until_approved = rec.state in ('draft', 'pending_approval', 'rejected')
            else:
                rec.hide_until_approved = False

    @api.depends(
        'move_type', 'move_ids.state', 'move_ids.picking_id',
        'is_internal_transfer', 'picking_type_id.code',
        'review_ids.status', 'validation_status',
    )
    def _compute_state(self):
        super()._compute_state()
        for rec in self:
            is_receipt = rec.picking_type_id.code == 'incoming'
            is_internal = rec.is_internal_transfer

            if not (is_receipt or is_internal):
                continue
            if rec.state in ('done', 'cancel'):
                continue  # never override terminal states

            if rec.validation_status in ('waiting', 'pending'):
                rec.state = 'pending_approval'
            elif rec.validation_status == 'validated':
                if is_receipt:
                    # Receipts: already Ready before approval; keep 'approved'
                    # so the receipt Validate button / check keep working.
                    rec.state = 'approved'
                elif rec.state == 'draft':
                    # Internal transfers: 'approved' only until Mark as To Do.
                    # Once the moves are confirmed, show the real stock state
                    # (Waiting / Ready) computed by super().
                    rec.state = 'approved'
            elif rec.validation_status == 'rejected':
                rec.state = 'rejected'
            # validation_status == 'no': leave whatever super() computed

    def _compute_tier_labels(self):
        user = self.env.user
        for record in self:
            reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
            tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id
            if tier_def:
                record.validate_label = tier_def.validate_button_label or "Validate"
                record.reject_label = tier_def.reject_button_label or "Reject"
                record.forward_label = tier_def.forward_button_label or "Forward"
                record.return_label = tier_def.return_button_label or "Return"
            else:
                record.validate_label = "Validate"
                record.reject_label = "Reject"
                record.forward_label = "Forward"
                record.return_label = "Return"

    def button_validate(self):
        # Block validation for internal transfers and receipts that still need approval.
        # NOTE: receipts in 'approved' state have validation_status='validated',
        # so need_validation is False — they pass through correctly.
        blocked = self.filtered(
            lambda p: (p.is_internal_transfer or p.picking_type_id.code == 'incoming')
            and p.need_validation
        )
        if blocked:
            raise UserError(_(
                "The following transfers require approval before they "
                "can be validated: %s"
            ) % ", ".join(blocked.mapped('name')))
        for record in self:
            if record.picking_type_id.code == 'incoming':
                if record.state != 'approved':
                    raise ValidationError(
                        "You cannot validate the receipt before approval."
                    )
        return super().button_validate()

    def request_validation(self):
        # For adjustments, run the base readiness checks before the tier flow.
        for rec in self:
            if getattr(rec, "is_adjustment", False):
                rec._check_adjustment_ready()
        return super().request_validation()

    def action_approve(self):
        for rec in self:
            rec.validate_tier()  # goes through the real mixin flow
        return True

    def _reset_moves_to_draft(self):
        """Roll the moves back so the picking really returns to Draft.
        restart_validation() only clears the reviews; the picking state is
        computed from move_ids, so without this it falls back to Ready."""
        self.ensure_one()
        moves = self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        if not moves:
            return
        moves._do_unreserve()
        moves.write({'state': 'draft'})

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ('approved', 'pending_approval'):
                raise UserError(_(
                    "Only transfers in 'Approved' or 'Pending Approval' "
                    "state can be reset to draft."
                ))
            rec.restart_validation()
        return True

    #def _segments_match(self, tier):
    #    """Segments are informational on the header; do not gate tiers by them."""
    #    return True

    #def _tier_definition_segments_exact_equal(self, record, tier_definition):
    #    """Same intent as _segments_match — pickings carry no segment fields."""
    #    return True
