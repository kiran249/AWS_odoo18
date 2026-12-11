from odoo import models, fields,api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
import json
from odoo.tools.safe_eval import safe_eval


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
                    if rec._name == 'account.journal':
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

    

    
    
    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "account.journal":
                rec._create_journal_history_entry(pending_reviews,status="approved")
            
        return res
    
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
    
        for rec in self:
            if rec._name == "account.journal":
                rec._create_journal_history_entry(pending_reviews, status="rejected")  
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
    
    
    
    def _create_journal_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'account_journal_id': rec.id,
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
            if rec._name == "account.journal":
                rec._create_journal_history_entry_request()
    
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
    
        return res




    def _create_journal_history_entry_request(self):
        self.ensure_one()  
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "account_journal_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",           
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
    
     
        
    
        
    
    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == 'account.journal':
               rec._create_journal_history_entry_restart() 
            if rec._name == 'account.journal' and rec.state not in ('draft'):
                rec.sudo().write({'state': 'draft'}) 
                # rec.onchange_partner_id()            
        return res
    
    
    
    def _create_journal_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "account_journal_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward """

        res = super()._get_history_relation_field(model)
        if model == 'account.journal':
            return 'account_journal_id'

        return res

