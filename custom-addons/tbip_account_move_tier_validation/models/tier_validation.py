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
                    if rec._name == 'account.move':
                        if hasattr(rec, "move_type") and rec.move_type:
                            if "move_type" in (tier.definition_domain or "") and rec.move_type not in (tier.definition_domain or ""):
                                continue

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
        valid_user_reviews = reviews.filtered(
            lambda r: r.status == "pending" and self.env.user in r.reviewer_ids
        )
    
        if not valid_user_reviews:
            return False
    
        pending_review_ids = valid_user_reviews.ids

        res = super()._validate_tier(reviews)
    
        # exists(): an on-approve action may have restarted the validation.
        approved_now = self.env['tier.review'].browse(pending_review_ids).exists().filtered(
            lambda r: r.status == "approved"
        )
    
        if not approved_now:
            return res
    
        for rec in self:   
            if rec._name == "account.move":
                rec._create_move_history_entry(
                    approved_now,
                    status="approved"
                )
                # rec._apply_tier_sub_status()
    
        return res

    # def _apply_tier_sub_status(self):
    #     """Keep sub_status_id in sync with how far the tier approval has
    #     progressed.

    #     - As long as there are still pending reviews (e.g. HOD has approved
    #       but Ordinator has not yet), the record is moved to the
    #       "Pending Ordinator Approval" sub status.
    #     - Once every tier has approved (self.validated is True), the vendor
    #       bill is automatically moved to 'approved' and the sub status is
    #       set to the model's "active" type sub status (e.g. "Ordinator
    #       Approved"), the same convention used for Procurement Plan.
    #     """
    #     SubStatus = self.env['sub.status']
    #     for rec in self:
    #         if rec._name != "account.move":
    #             continue

    #         if rec.validated:
    #             if rec.state == 'pending_approval':
    #                 rec.action_approve()
    #         else:
    #             pending_sub_status = SubStatus.search([
    #                 ('status_type', '=', 'pending'),
    #                 ('model_ids.model', '=', rec._name),
    #             ], limit=1)
    #             if pending_sub_status:
    #                 rec.sudo().write({'sub_status_id': pending_sub_status.id})
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        # Write the history first: on a posted bill the on-reject action
        # (Set to Draft) unposts it and deletes these reviews.
        for rec in self:
            if rec._name == "account.move":
                rec._create_move_history_entry(pending_reviews, status="rejected")
        return super()._rejected_tier(reviews)
    
    def _create_move_history_entry(self, reviews, status):
        """Create move history only for the reviews being processed now."""
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'move_id': rec.id,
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
    
    
    
    def request_validation(self):
        created_trs = super().request_validation()
        moves = self.filtered(lambda r: r._name == "account.move")
        for rec in moves:
            # if rec.move_type in ("in_invoice"):
            #     rec._check_treasury_type_selected()
            rec._check_bill_minimum()
            if rec.move_type in ("in_invoice", "in_refund"):
                if self.company_id.enable_bill_tax_control:
                    rec._process_bill_tax_control()
            if rec.move_type in ("in_invoice", "in_refund"):
                if not rec.invoice_line_ids:
                    raise UserError(_(
                        "The document cannot be sent for approval without Invoice/Bill lines."
                    ))
                # if rec.amount_total == 0:
                #     raise UserError(_(
                #         "The document cannot be sent for approval because the bill amount is zero."
                #     ))
            else:
                if not rec.line_ids:
                    raise UserError(_(
                        "The journal entry must have at least one line before requesting approval."
                    ))
      
            if rec.bill_type_id.bill_type == 'off_budget_bill':
                rec._check_off_budget_contract_balance()
            if rec.bill_type_id.bill_type == 'smart_cash_request_bill':
                rec._check_smart_cash_financial_limit()     
            if rec.revenue_type in ("receive", "refund"):
                rec._check_revenue_lines_required()
            if rec.inter_government_transfer:  
                rec._send_inter_government_transfer_cash_limit_reminder()              
                rec._check_inter_government_transfer_cash_limit() 
        created_records = self.env["account.move"]
        for tr in created_trs:
            if tr.model == "account.move":
                created_records |= self.env[tr.model].browse(tr.res_id)
    
        for rec in created_records:
            rec.action_check_required_documents()
            rec.validate_documents()
            rec.check_doc_expiry()
            rec._create_move_history_entry_request()
            if rec.company_id.enable_budget_control:
                rec.action_check_budget()
            if rec.company_id.enable_cash_plan_control:
                rec.action_check_monthly_cash_plan()
            if rec.state not in ("pending_approval", "approved"):
                rec.sudo().write({"state": "pending_approval"})
    
        return created_trs


    def _create_move_history_entry_request(self):
        self.ensure_one()  
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "move_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",           
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
        
    def _create_move_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "move_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
    
    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == 'account.move':
                rec._create_move_history_entry_restart()  
            if rec._name == 'account.move' and rec.state == 'posted':
                # Posted at the Ordinator step: unpost properly so the
                # journal entries and obligation are reversed.
                rec.sudo().button_draft()
            if rec._name == 'account.move' and rec.state not in ('draft'):
                SubStatus = self.env['sub.status']
                active_sub_status = SubStatus.search([
                    ('status_type', '=', 'new'),
                    ('model_ids.model', '=', rec._name),
                ], limit=1)
                rec.sudo().write({'state': 'draft',"sub_status_id":active_sub_status.id if active_sub_status else False})           
        return res
    
    
    
    
    
    
   

    
    
    

