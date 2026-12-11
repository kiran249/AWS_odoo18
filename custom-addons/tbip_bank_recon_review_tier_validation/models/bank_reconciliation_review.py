

from odoo import fields, models


class BankReconciliationReview(models.Model):
    _name = "bank.reconciliation.review"
    _inherit = ["bank.reconciliation.review", "tier.validation"]

    _state_from = ["draft", "pending_approval"]
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        copy=False,
    )

    move_history_ids = fields.One2many(
        "history.move",
        "bank_reconciliation_review_id",
        string="History",
    )

    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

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
                    tier_def.validate_button_label or "Validate"
                )
                record.reject_label = tier_def.reject_button_label or "Reject"
                record.forward_label = (
                    tier_def.forward_button_label or "Forward"
                )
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

    def _tier_definition_segments_exact_equal(self, record, tier_definition):
        """Bank reconciliation reviews carry no segment fields, so segment
        matching is skipped."""
        return True
