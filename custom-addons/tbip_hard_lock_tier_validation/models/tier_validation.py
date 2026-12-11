from odoo import models, fields
from odoo.exceptions import AccessError

HARD_LOCK_MODEL = "account.hard.lock"


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == HARD_LOCK_MODEL:
                rec._create_hard_lock_history_entry(pending_reviews, status="approved")
        return res

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == HARD_LOCK_MODEL:
                rec._create_hard_lock_history_entry(pending_reviews, status="rejected")
        return res

    def _hard_lock_next_history_sequence(self):
        self.ensure_one()
        return max(self.move_history_ids.mapped("sequence") or [0]) + 1

    def _create_hard_lock_history_entry(self, reviews, status):
        History = self.env["history.move"]
        for rec in self:
            next_sequence = rec._hard_lock_next_history_sequence()
            for review in reviews:
                History.create({
                    "hard_lock_id": rec.id,
                    "sequence": next_sequence,
                    "requested_by": review.requested_by.id,
                    "description": review.definition_id.name,
                    "status": status,
                    "todo_by": review.reviewer_id.id,
                    "done_by": rec.env.user.id,
                    "validation_date": fields.Datetime.now(),
                    "comment": review.comment or "",
                })
                next_sequence += 1

    def request_validation(self):
        res = super().request_validation()
        for rec in self:
            if rec._name == HARD_LOCK_MODEL:
                # Authorization document checks (only if the hard lock model
                # carries the auth.document mixin).
                if hasattr(rec, "action_check_required_documents"):
                    rec.action_check_required_documents()
                    rec.validate_documents()
                    rec.check_doc_expiry()
                rec._create_hard_lock_history_entry_simple("Requested for Approval")
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
        return res

    def restart_validation(self):
        if self._name == HARD_LOCK_MODEL and \
                not self.env.user.has_group("base.group_system"):
            raise AccessError("Only administrators can restart validation.")
        res = super().restart_validation()
        for rec in self:
            if rec._name == HARD_LOCK_MODEL:
                rec._create_hard_lock_history_entry_simple("Approval Restarted")
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})
        return res

    def _create_hard_lock_history_entry_simple(self, description):
        """History line for request / restart of validation."""
        self.ensure_one()
        self.env["history.move"].create({
            "hard_lock_id": self.id,
            "sequence": self._hard_lock_next_history_sequence(),
            "description": description,
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward."""
        res = super()._get_history_relation_field(model)
        if model == HARD_LOCK_MODEL:
            return "hard_lock_id"
        return res
