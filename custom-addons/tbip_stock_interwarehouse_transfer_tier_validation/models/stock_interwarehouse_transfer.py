from odoo import _, fields, models
from odoo.exceptions import UserError


class StockInterwarehouseTransfer(models.Model):
    _name = "stock.interwarehouse.transfer"
    _inherit = ["stock.interwarehouse.transfer", "tier.validation"]

    # The existing ``state`` field is computed/stored from the picking states,
    # so the tier validation workflow is driven by its own approval field.
    _state_from = ["draft", "pending_approval", "approved"]

    move_history_ids = fields.One2many(
        "history.move",
        "interwarehouse_transfer_id",
        string="History",
    )
    

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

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

    # === ACTION METHODS ===

    def action_approve(self):
        for rec in self:
            if rec.state != "approved":
                rec.sudo().write({"state": "approved"})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state != "draft":
                rec.sudo().write({"state": "draft"})
        return True

    def action_confirm(self):
        for rec in self:
            if rec.validated:
                continue
            if rec.review_ids or rec.need_validation:
                raise UserError(
                    _(
                        "Transfer %(name)s must be approved before it can be "
                        "confirmed.",
                        name=rec.name,
                    )
                )
        res = super().action_confirm()

        for rec in self:
            # keep the receipt in Draft — must run BEFORE the delivery is done,
            # otherwise _action_done() propagates and sets it to Ready

            outgoing = rec.picking_ids.filtered(
                lambda p: p.picking_type_id.code == "outgoing"
                          and p.state not in ("done", "cancel")
            )
            for picking in outgoing:
                picking.action_assign()
                for move in picking.move_ids.filtered(
                        lambda m: m.state not in ("done", "cancel")
                ):
                    move.quantity = move.product_uom_qty
                picking.with_context(skip_backorder=True).button_validate()

        return res


    def _tier_definition_segments_exact_equal(self, record, tier_definition):
        """Inter-warehouse transfers carry no segment fields, so segment
        matching is skipped. Drop this override if you later want the tiers to
        be resolved per segment."""
        return True
