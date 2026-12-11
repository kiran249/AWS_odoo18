# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.tools.safe_eval import safe_eval


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _compute_need_validation(self):
        super()._compute_need_validation()
        TierDefinition = self.env["tier.definition"].with_context(active_test=True)
        company_enable_approval = self.env.company.enable_approval_workflow

        for rec in self:
            if rec._name != "sale.order":
                continue

            rec.need_validation = False

            if isinstance(rec.id, models.NewId):
                continue

            if not company_enable_approval:
                rec.review_ids = False
                continue

            tiers = TierDefinition.search([
                ("active", "=", True),
                ("model", "=", "sale.order"),
            ])

            valid_tiers = []
            for tier in tiers:
                if tier.definition_domain:
                    try:
                        domain = safe_eval(tier.definition_domain)
                    except Exception:
                        domain = []
                    if not rec.search_count([("id", "=", rec.id)] + domain):
                        continue
                if rec.evaluate_tier(tier):
                    valid_tiers.append(tier)

            rec.need_validation = (
                bool(valid_tiers)
                and not rec.review_ids
                and rec._check_state_from_condition()
            )

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "sale.order":
                rec._create_sale_history_entry(pending_reviews, status="approved")
                if rec.validated:
                    rec.sudo().write({"state": "approved"})
        return res

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "sale.order":
                rec._create_sale_history_entry(pending_reviews, status="rejected")
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})
        return res

    def _create_sale_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1
            for review in reviews:
                rec.move_history_ids.create({
                    'sale_id': rec.id,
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
            if rec._name == "sale.order":
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()  
                rec._create_sale_history_entry_request()
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
        return res

    def _create_sale_history_entry_request(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "sale_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "sale.order":
                rec._create_sale_history_entry_restart()
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})
        return res

    def _create_sale_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "sale_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward."""
        res = super()._get_history_relation_field(model)
        if model == 'sale.order':
            return 'sale_id'
        return res

    #def _tier_exception_models(self):
    #    res = super()._tier_exception_models()
    #    return res | {'sale.order'}
