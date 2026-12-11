from odoo import api, models, fields,_
from odoo.exceptions import ValidationError

class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"
    
    
    
    
    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "budget.contingency":
                rec._create_budget_contingency_history_entry(pending_reviews,status="approved")          
        return res
    
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews) 
        for rec in self:
            if rec._name == "budget.contingency":
                rec._create_budget_contingency_history_entry(pending_reviews, status="rejected")
        return res


    def _create_budget_contingency_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1
            for review in reviews:
                rec.move_history_ids.create({
                    'budget_contingency_id': rec.id,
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
        for rec in self:
            if rec._name == "budget.contingency" and rec.type == "emergency":
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()
                total_amount = sum(
                    rec.contingency_to_ids.mapped('additional_budget_granted')
                )

                if total_amount > rec.emergency_balance:
                    raise ValidationError(_(
                        "The Total Emergency Advance amount (%.2f) cannot exceed the available Emergency Balance (%.2f)."
                    ) % (total_amount, rec.emergency_balance))
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()      

        res = super().request_validation()

        for rec in self:
            if rec._name == "budget.contingency":
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()
                rec._create_budget_contingency_history_entry_request()
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})

        return res


    def _create_budget_contingency_history_entry_request(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1    
        self.move_history_ids.create({
            "budget_contingency_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
           
    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "budget.contingency":
                rec._create_budget_contingency_history_entry_restart()
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})

        return res


    def _create_budget_contingency_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "budget_contingency_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
        
    def _get_history_relation_field(self, model):
        """Supporting function for forward """          
        res = super()._get_history_relation_field(model)
        if model == 'budget.contingency':
            return 'budget_contingency_id'
        return res
        
        
    