from odoo import models, fields, api, _
from odoo.exceptions import UserError


class SmartCashRequestTierValidation(models.Model):
    _name = "smart.cash.request"
    _inherit = ["smart.cash.request", "tier.validation"]

    _state_from = ["draft", "pending_approval", "approved"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

    move_history_ids = fields.One2many(
        "history.move",
        "smart_cash_request_id",
        string="History"
    )


    def _compute_tier_labels(self):
        user = self.env.user

        for record in self:
            reviews = record.review_ids.filtered(
                lambda r: r.reviewer_id == user
            )

            tier_def = (
                reviews[:1].definition_id
                or record.review_ids[:1].definition_id
            )

            if tier_def:
                record.validate_label = (
                    tier_def.validate_button_label or _("Validate")
                )
                record.reject_label = (
                    tier_def.reject_button_label or _("Reject")
                )
                record.forward_label = (
                    tier_def.forward_button_label or _("Forward")
                )
                record.return_label = (
                    tier_def.return_button_label or _("Return")
                )
            else:
                record.validate_label = _("Validate")
                record.reject_label = _("Reject")
                record.forward_label = _("Forward")
                record.return_label = _("Return")


    def action_approve(self):
        self.write({
            "state": "approved",
        })


    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ("pending_approval", "approved"):
                raise UserError(
                    _(
                        "Only Smart Cash Requests in Pending Approval or Approved state can be reset to Draft."
                    )
                )

        self.write({
            "state": "draft",
        })

        return True
    

    
