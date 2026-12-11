from odoo import models, fields,api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
import json
from odoo.tools.safe_eval import safe_eval
CLOSURE_REQUESTS = ('request_cancel', 'request_terminate')
CLOSURE_ACTIONS = {
    'request_cancel': 'cancel',
    'request_terminate': 'terminate',
}



class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'
    
    
    
    def _compute_need_validation(self):
            super(TierValidation, self)._compute_need_validation()
            TierDefinition = self.env["tier.definition"].with_context(active_test=True)            
            company_enable_approval = self.env.company.enable_approval_workflow

            for rec in self:
                rec.need_validation = False

                if isinstance(rec.id, models.NewId):
                    continue
                
                if not company_enable_approval:
                    rec.review_ids = False 
                    continue


                tiers = TierDefinition.search([
                    ("active", "=", True),
                    ("model", "=", rec._name),
                ])

                matching_tiers = []
                valid_tiers = []

                for tier in tiers:
                    if rec._name == 'purchase.order':
                        if tier.definition_domain:
                            try:
                                domain = safe_eval(tier.definition_domain)
                            except Exception:
                                domain = []
                            if not rec.search_count([("id", "=", rec.id)] + domain):
                                continue

                    if rec._segments_match(tier):
                        matching_tiers.append(tier)
                        if rec.evaluate_tier(tier):
                            valid_tiers.append(tier)


                rec.need_validation = (
                    bool(valid_tiers)
                    and not rec.review_ids
                    and rec._check_state_from_condition()
                )

    

    def validate_tier(self):
        self.ensure_one()

        if (
            self._name == "purchase.order"
            and not self.env.context.get('skip_closure_wizard')
            and self.sub_status_type in CLOSURE_ACTIONS
        ):
            return self.action_open_cancellation_wizard(CLOSURE_ACTIONS[self.sub_status_type])

        return super().validate_tier()
    
    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "purchase.order":
                rec._create_purchase_history_entry(pending_reviews,status="approved")
            
        return res
    
    
    
    def _tier_validation_check_state_on_write(self, vals):
        # Preserve the existing expense posting exception.
        if self.env.context.get("expense_posting_skip_validation"):
            return

        if self.env.context.get("skip_closure_reject"):
            purchase_orders = self.filtered(
                lambda rec: rec._name == "purchase.order"
            )
            other_records = self - purchase_orders

            # Skip validation only for Purchase Orders.
            # All other models use the original base implementation.
            if other_records:
                return super(
                    TierValidation, other_records
                )._tier_validation_check_state_on_write(vals)

            return

        return super()._tier_validation_check_state_on_write(vals)
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
    
        for rec in self:
            if rec._name == "purchase.order":
                rec._create_purchase_history_entry(pending_reviews, status="rejected")  
        return res
    
    
    def _tier_definition_segments_exact_equal(self, rec, td):
        for i in range(1, 11):
            seg_field = f"segment{i}"
            td_val = getattr(td, seg_field, False)
            rec_val = getattr(rec, seg_field, False)
            if not td_val and not rec_val:
                continue
            if td_val and rec_val and getattr(td_val, "id", None) == getattr(rec_val, "id", None):
                continue
            return False
        return True
    
    
    
    def _create_purchase_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'purchase_id': rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': status,
                    'todo_by': review.reviewer_id.id,
                    'done_by': rec.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': review.comment or '',
                })
                # Increment for next review
                next_sequence += 1

    
    
    
    
    
    
    def request_validation(self):
    
        res = super().request_validation()
        for rec in self:

            if rec._name == "purchase.order":
                rec._check_contract_minimum_amount()
                rec._check_payment_milestone_lines()
                rec._check_milestone_product_coverage()
                rec._check_is_milestone_achievement()
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()
                rec._create_purchase_history_entry_request()

                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
    
        return res




    def _create_purchase_history_entry_request(self):
        self.ensure_one()  
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "purchase_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",           
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
    
     
        
    
        
    def restart_validation(self):
        # a pending cancel/terminate request is never restarted
        pending_closure = self.filtered(
            lambda r: r._name == 'purchase.order'
            and r.state == 'pending_approval'
            and r.sub_status_type in CLOSURE_REQUESTS
        )
        records = self - pending_closure
        if not records:
            return True

        res = super(TierValidation, records).restart_validation()
        for rec in records:
            if rec._name != 'purchase.order':
                continue
            rec._create_purchase_history_entry_restart()
            if rec.state != 'draft':
                rec.sudo().write({'state': 'draft'})
                # keep the sub status when it is a closure request
                if rec.sub_status_type not in CLOSURE_REQUESTS:
                    rec.sudo().write({'sub_status_id': False})
        return res
    # def restart_validation(self):
    #     res = super().restart_validation()
    #     for rec in self:
    #         if rec._name == 'purchase.order':
    #            rec._create_purchase_history_entry_restart() 
    #         if rec._name == 'purchase.order' and rec.state not in ('draft'):
    #             rec.sudo().write({'state': 'draft'})
    #             rec.sudo().write({'sub_status_id':False})
    #             # rec.onchange_partner_id()            
    #     return res
    
    
    
    def _create_purchase_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "purchase_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

