from odoo import api, models, fields,_
from odoo.exceptions import UserError,ValidationError
from odoo.tools.misc import formatLang
from datetime import datetime,date



class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "budget.calendar":
                rec._create_budget_calendar_history_entry(pending_reviews,status="approved")

        return res


    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "budget.calendar":
                rec._create_budget_calendar_history_entry(pending_reviews, status="rejected")
        return res


    def _create_budget_calendar_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'budget_calendar_id': rec.id,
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

    # def _tier_exception_models(self):
    #     res = super()._tier_exception_models()
    #     return res | {'budget.calendar'}
    
    def request_validation(self):
        res = super().request_validation()

        for rec in self:
            if rec._name != "budget.calendar":
                continue

    
            """for line in rec.line_ids:
               if not line.first_request_approval_date:
                   line.first_request_approval_date = fields.Datetime.now()"""
            rec.action_check_required_documents()
            rec.validate_documents()
            rec.check_doc_expiry()
            rec._create_budget_calendar_history_entry_request()


            if rec.state not in ("pending_approval", "approved"):
                rec.sudo().write({"state": "pending_approval"})
    
        return res

    def _create_budget_calendar_history_entry_request(self):
        """Create budget calendar history entry when a budget is sent for validation."""
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "budget_calendar_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })



    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "budget.calendar":
                rec._create_budget_calendar_history_entry_restart()
                """for line in rec.line_ids:
                    line.first_request_approval_date = False
                    line.final_approved_date = False"""
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})

        return res


    def _create_budget_calendar_history_entry_restart(self):
        """Create budget calendar history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "budget_calendar_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward """

        res = super()._get_history_relation_field(model)
        if model == 'budget.calendar':
            return 'budget_calendar_id'

        return res
    
    
    

