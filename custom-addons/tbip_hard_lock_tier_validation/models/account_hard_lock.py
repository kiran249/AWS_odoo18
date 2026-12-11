from odoo import models, fields, _,api, Command
from odoo.exceptions import UserError

HARD_LOCK_APPROVE_ACTION = "tbip_hard_lock_tier_validation.action_hard_lock_approved"


class AccountHardLock(models.Model):
    _name = "account.hard.lock"
    _inherit = ["account.hard.lock", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    # The states used by the tier flow. Defined here in full, so the base
    # account.hard.lock model does not need to carry a state field.
    # state = fields.Selection(
    #     selection=[
    #         ("draft", "Draft"),
    #         ("pending_approval", "Pending Approval"),
    #         ("approved", "Approved"),
    #     ],
    #     string="Status",
    #     default="draft",
    #     required=True,
    #     copy=False,
    # )

    move_history_ids = fields.One2many(
        "history.move", "hard_lock_id", string="History"
    )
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

    
    def action_tier_approve(self):
        for rec in self:
            if rec.state != "approved":
                rec.sudo().write({"state": "approved"})
        return True

    def action_tier_reset_to_draft(self):
        for rec in self:
            if rec.state not in ["approved", "pending_approval"]:
                raise UserError(_(
                    "Only Hard Locks in 'Approved' or 'Pending Approval' "
                    "state can be reset to draft."
                ))
            rec.sudo().write({"state": "draft"})
        return True

    # ------------------------------------------------------------------
    # Final approval (Hard Lock: Set to Approved)
    # ------------------------------------------------------------------

    def _get_hard_lock_approval_reviews(self, reviews):
        """Reviews whose tier runs the 'Hard Lock: Set to Approved' action."""
        action = self.env.ref(HARD_LOCK_APPROVE_ACTION, raise_if_not_found=False)
        if not action:
            return reviews.browse()
        return reviews.filtered(lambda r: r.definition_id.server_action_id == action)

    def _get_hard_lock_reviews_to_approve(self, reviews):
        """Reviews the current user approves with this action."""
        user = self.env.user
        return reviews.filtered(
            lambda r: r.status in ("waiting", "pending") and user in r.reviewer_ids
        )

    def _check_hard_lock_final_approval(self, reviews_to_approve):
        """The Hard Lock approval must be the last open review."""
        self.ensure_one()
        remaining = self.review_ids - reviews_to_approve
        if remaining.filtered(lambda r: r.status in ("waiting", "pending")):
            raise UserError(_(
                "Hard Lock must be the last approval. "
                "Please check the Tier Definition."
            ))

    def validate_tier(self):
        """Open the audit statement wizard before the final approval."""
        self.ensure_one()
        if self.env.context.get("hard_lock_audit_confirmed"):
            return super().validate_tier()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(
            lambda x: x.sequence in sequences or x.approve_sequence_bypass
        )
        reviews_to_approve = self._get_hard_lock_reviews_to_approve(reviews)
        if not self._get_hard_lock_approval_reviews(reviews_to_approve):
            return super().validate_tier()
        self._check_hard_lock_final_approval(reviews_to_approve)
        return self._action_open_hard_lock_audit_wizard()

    def _action_open_hard_lock_audit_wizard(self):
        self.ensure_one()
        view = self.env.ref(
            "tbip_account_lock_date.view_hard_lock_audit_document_wizard_form"
        )
        return {
            "name": _("Upload Financial Audit Statement"),
            "type": "ir.actions.act_window",
            "res_model": "hard.lock.audit.document.wizard",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "view_id": view.id,
            "target": "new",
            "context": {
                "default_hard_lock_id": self.id,
                "default_audit_document_ids": [
                    Command.set(self.audit_document_ids.ids)
                ],
            },
        }

    def _validate_tier(self, tiers=False):
        """Guard every approval path (form, comment wizard, batch)."""
        self.ensure_one()
        reviews_to_approve = self._get_hard_lock_reviews_to_approve(
            tiers or self.review_ids
        )
        if self._get_hard_lock_approval_reviews(reviews_to_approve):
            self._check_hard_lock_final_approval(reviews_to_approve)
            if not self.audit_document_ids:
                raise UserError(_(
                    "Please upload the Completed Financial Audit Statement "
                    "using the Validate button on the Hard Lock record."
                ))
        return super()._validate_tier(tiers)
