from odoo import api, models, fields,_

class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"
    
    
    
    def _validate_tier(self,reviews):
        valid_user_reviews = reviews.filtered(lambda r:r.status == "pending"
                and self.env.user in r.reviewer_ids)
    
        if not valid_user_reviews:
            return False
        pending_review_ids = valid_user_reviews.ids 
        res = super()._validate_tier(reviews)
        
        for rec in self:
            if rec._name != "po.requisition":
                continue
            
            approved_now = self.env['tier.review'].browse(pending_review_ids).filtered(
                lambda r: r.status == "approved"
            )
                
            if approved_now:
                rec._create_po_requisition_history_entry(
                    approved_now,
                    status="approved"
                )
                
        return res
    
    def _rejected_tier(self,reviews):
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "po.requisition":
                rec._create_po_requisition_history_entry(reviews,status="rejected")
        return res

    def _create_po_requisition_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'po_requisition_id': rec.id,  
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
            if rec._name == "po.requisition":
                print("--------requisition request validation----------",rec._name)
                rec._create_po_requisition_history_entry_request()

                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})

        return res

                
                
    def _create_po_requisition_history_entry_request(self):
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        print("--------_create_requisition_history_entry_request----------",)
        self.move_history_ids.create({
            "po_requisition_id": self.id, 
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
        
    
    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "po.requisition":
                rec._create_po_requisition_history_entry_restart()

                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})

        return res
        
        
    def _create_po_requisition_history_entry_restart(self):
        """Create budget history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "po_requisition_id": self.id,  
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
        
    
    # def _forward_tier(self, reviews):
    #     to_be_forwarded = reviews.filtered(lambda r:r.status == 'pending'
    #                                        and self.env.user in r.reviewer_ids
    #     )  
    #     res = super()._forward_tier(reviews)
    #     for rec in self:
    #         if rec._name == "po.requisition" and to_be_forwarded:
    #             rec._create_po_forward_history_entry_requisition(to_be_forwarded)
    #     return res
    #
    #
    # def _create_po_forward_history_entry_requisition(self, reviews):
    #     ForwardWizard = self.env['tier.validation.forward.wizard']
    #     for rec in self:
    #         existing_sequences = rec.move_history_ids.mapped("sequence")
    #         next_sequence = max(existing_sequences or [0]) + 1
    #
    #
    #         forward_wizard = ForwardWizard.search(
    #             [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
    #             order='id desc',
    #             limit=1
    #         )
    #
    #         forward_user = forward_wizard.forward_reviewer_id.id if forward_wizard else False
    #         # forward_comment = forward_wizard.forward_description or ''
    #         status = ('escalated' if self.env.context.get('is_escalation') else 'forwarded')
    #
    #         for review in reviews:
    #             rec.move_history_ids.create({
    #                 'po_requisition_id': rec.id,
    #                 'sequence': next_sequence,
    #                 'requested_by': review.requested_by.id,
    #                 'description': review.definition_id.name,
    #                 'status': status,
    #                 'todo_by': forward_user,  
    #                 'done_by': rec.env.user.id,
    #                 'validation_date': fields.Datetime.now(),
    #                 'comment': review.comment,
    #             })
    #             next_sequence += 1
