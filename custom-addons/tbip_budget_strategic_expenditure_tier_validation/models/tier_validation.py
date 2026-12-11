# -*- coding: utf-8 -*-
from odoo import models, fields

SCEC_MODEL = "strategic.expenditure.ceiling"


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == SCEC_MODEL:
                rec._create_scec_history_entry(pending_reviews, status="approved")
        #         if rec.validated:
        #             rec.sudo().write({"state": "approved"})
        # return res

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == SCEC_MODEL:
                rec._create_scec_history_entry(pending_reviews, status="rejected")
                # if rec.state != "draft":
                #     rec.sudo().write({"state": "draft"})
        return res

    def _create_scec_history_entry(self, reviews, status):
        for rec in self:
            next_sequence = max(rec.move_history_ids.mapped("sequence") or [0]) + 1
            for review in reviews:
                rec.move_history_ids.create({
                    'strategic_expenditure_ceiling_id': rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': status,
                    'todo_by': review.reviewer_id.id,
                    'done_by': rec.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': review.comment or '',
                })
                next_sequence += 1

    def request_validation(self):
        res = super().request_validation()
        for rec in self:
            if rec._name == SCEC_MODEL:
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()
                rec._create_scec_history_entry_simple("Requested for Approval")
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
        return res

    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == SCEC_MODEL:
                rec._create_scec_history_entry_simple("Approval Restarted")
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})
        return res

    def _create_scec_history_entry_simple(self, description):
        """History line for request / restart actions."""
        self.ensure_one()
        next_sequence = max(self.move_history_ids.mapped("sequence") or [0]) + 1
        self.move_history_ids.create({
            "strategic_expenditure_ceiling_id": self.id,
            "sequence": next_sequence,
            "description": description,
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward."""
        res = super()._get_history_relation_field(model)
        if model == SCEC_MODEL:
            return 'strategic_expenditure_ceiling_id'
        return res

    # def _tier_exception_models(self):
    #     res = super()._tier_exception_models()
    #     return res | {SCEC_MODEL}
