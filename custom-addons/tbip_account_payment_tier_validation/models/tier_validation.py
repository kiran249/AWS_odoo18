from odoo import models, fields,api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
import json
from odoo.tools.safe_eval import safe_eval
from markupsafe import Markup, escape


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
    
                # print("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!",rec.name)
                
                tiers = TierDefinition.search([
                    ("active", "=", True),
                    ("model", "=", rec._name),
                ])
    
                matching_tiers = []
                valid_tiers = []
    
                for tier in tiers:
                    if rec._name == 'account.payment':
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
        approved_now = self.env['tier.review'].browse(pending_review_ids).filtered(
            lambda r: r.status == "approved"
        )
    
        if not approved_now:
            return res
    
        for rec in self:   
            if rec._name == "account.payment":
                rec._create_payment_history_entry(
                    approved_now,
                    status="approved"
                )
    
        return res
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "account.payment":
                rec._create_payment_history_entry(pending_reviews, status="rejected")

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
    
    
    
    def _create_payment_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'payment_id': rec.id,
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
        created_trs = super().request_validation()
    
        payments = self.filtered(lambda r: r._name == "account.payment")   
        for rec in payments:
            if rec.amount <= 0:
                raise UserError(_("Payment amount should be greater than zero!"))
    
        
        created_records = self.env["account.payment"]
        for tr in created_trs:
            if tr.model == "account.payment":
                created_records |= self.env[tr.model].browse(tr.res_id)
    
        
        for rec in created_records:
            rec._create_payment_history_entry_request()
            # if rec.company_id.enable_cash_plan_control:
            #     rec.action_check_cash_plan()
    
            if rec.state not in ("pending_approval", "approved"):
                rec.sudo().write({"state": "pending_approval"})
    
        if created_trs and any(created_records.mapped("can_review")):
            created_records._update_counter({"review_created": True})
            created_records._notify_review_requested(created_trs)
    
        return created_trs




    def _create_payment_history_entry_request(self):
        self.ensure_one()  
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "payment_id": self.id,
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
        
    
    # def restart_validation(self):
    #     res = super().restart_validation()
    #     for rec in self:
    #         if rec._name == 'account.payment':
    #            rec._create_payment_history_entry_restart() 
    #            print("//////////////////////////////", rec._name)
    #            active_sub_status = self.env['sub.status'].search([
    #            ('status_type', '=', 'new'),
    #            ('model_ids.model', '=', rec._name),], limit=1)
    #            print("//////////////////////////////active_sub_status-------", active_sub_status)
    #            rec.sudo().write({'state': 'draft','sub_status_id':active_sub_status.id})
    #             # rec.onchange_partner_id()            
    #     return res

    def restart_validation(self):
        res = super().restart_validation()

        for rec in self:
            if rec._name == 'account.payment':
                rec._create_payment_history_entry_restart()

                active_sub_status = self.env['sub.status'].search([
                    ('status_type', '=', 'new'),
                    ('model_ids.model', '=', rec._name),
                ], limit=1)


                rec.sudo().write({
                    'state': 'draft',
                    'sub_status_id': active_sub_status.id,
                })

                rec.invalidate_recordset([
                    'state',
                    'sub_status_id',
                ])

        return res
    
    
    
    def _create_payment_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "payment_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
        
        
    def _tier_validation_check_state_on_write(self, vals):
        if self.env.context.get("expense_posting_skip_validation"):
            return
        for rec in self:
            if rec._name == "account.move" and rec.move_type == "entry":
                continue
            if rec._name == "account.move" and (getattr(rec, "origin_payment_id", False) or getattr(rec, "tax_cash_basis_origin_move_id", False)):
                continue
            
            if rec._name == "account.payment" and getattr(rec, "memo", False):
                continue
            # if rec._name == "account.move" and getattr(rec, "origin_payment_id", False):
            #     continue
            if rec._check_state_conditions(vals):
                
                if rec.need_validation:
                    
                    # try to validate operation
                    reviews = rec.request_validation()
                    rec._validate_tier(reviews)
                    if rec.validation_status != "validated":
                        
                        pending_reviews = reviews.filtered(
                            lambda r: r.status == "pending"
                        ).mapped("name")
                        
                        raise ValidationError(
                            self.env._(
                                "This action needs to be validated for at least "
                                "one record. Reviews pending:\n - %s "
                                "\nPlease request a validation.",
                                "\n - ".join(pending_reviews),
                            )
                        )
                if rec.review_ids and rec.validation_status != "validated":
                    raise ValidationError(
                        self.env._(
                            "A validation process is still open for at least "
                            "one record."
                        )
                    )
                
    # def reject_tier(self, has_comment=False):
    #     self.ensure_one()

    #     ctx = self.env.context

    #     # ============================================================
    #     # 1. ACCOUNT PAYMENT - FIRST REJECTION CLICK
    #     # ============================================================
    #     # On the first click, don't reject immediately.
    #     # Open the rejection confirmation wizard.
    #     if self._name == 'account.payment':
    #         if not ctx.get('reject_confirmed'):
    #             return {
    #                 'name': _('Reject Payment'),
    #                 'type': 'ir.actions.act_window',
    #                 'res_model': 'payment.reject.wizard',
    #                 'view_mode': 'form',
    #                 'target': 'new',
    #                 'context': {
    #                     'default_payment_id': self.id,
    #                     'default_has_comment': has_comment,
    #                 },
    #             }

    #     # ============================================================
    #     # 2. RESET COMMENT FLAG
    #     # ============================================================
    #     if has_comment:
    #         self.has_comment = False

    #     # ============================================================
    #     # 3. PERFORM ACTUAL TIER REJECTION
    #     # ============================================================

    #     res = super().reject_tier()
    #     print("///Context: ", self.env.context)

    #     # ============================================================
    #     # 4. ACCOUNT PAYMENT - SET REJECTED SUB STATUS
    #     # ============================================================
    #     if self._name == 'account.payment':

    #         SubStatus = self.env['sub.status']

    #         rejected_sub_status = SubStatus.search([
    #             ('status_type', '=', 'rejected'),
    #             ('model_ids.model', '=', self._name),
    #         ], limit=1)

    #         if rejected_sub_status:
    #             self.sudo().write({
    #                 'sub_status_id': rejected_sub_status.id,
    #             })

    #         # ========================================================
    #         # 5. FIND PAYMENT ORDER CONTAINING THIS PAYMENT REQUEST
    #         # ========================================================
    #         payment_order = self.env['payment.order'].search([
    #             (
    #                 'payment_request_line_ids.payment_request_id',
    #                 '=',
    #                 self.id,
    #             )
    #         ], limit=1)

    #         # ========================================================
    #         # 6. REFRESH PAYMENT ORDER PAYMENT REQUESTS
    #         # ========================================================
    #         if payment_order:
    #             payment_order.action_fetch_payment_requests(
    #                 raise_if_empty=False
    #             )

    #     # ============================================================
    #     # 7. REVERSE ENCUMBRANCE NOTIFICATION
    #     # ============================================================
    #     if ctx.get('reverse_encumbrance'):

    #         bill = self.bill_id

    #         if bill and bill.create_uid:

    #             message = _(
    #                 'Payment %(payment_no)s associated with Bill '
    #                 '%(bill_no)s has been rejected. Please reverse '
    #                 'the obligation and commitment created against this bill.',
    #                 payment_no=self.name,
    #                 bill_no=bill.name,
    #             )

    #             creator_partner = bill.create_uid.partner_id

    #             # ----------------------------------------------------
    #             # Make sure Bill creator is a follower
    #             # ----------------------------------------------------
    #             if creator_partner not in bill.message_partner_ids:
    #                 bill.message_subscribe(
    #                     partner_ids=[creator_partner.id]
    #                 )

    #             # ----------------------------------------------------
    #             # Post notification
    #             # ----------------------------------------------------
    #             bill.message_post(
    #                 body=message,
    #                 subject=_('Payment Rejected'),
    #                 message_type='notification',
    #                 partner_ids=[creator_partner.id],
    #             )

    #             # ----------------------------------------------------
    #             # Real-time browser notification
    #             # ----------------------------------------------------
    #             self.env['bus.bus']._sendone(
    #                 creator_partner,
    #                 'simple_notification',
    #                 {
    #                     'title': _('Payment Rejected'),
    #                     'message': message,
    #                     'type': 'warning',
    #                     'sticky': True,
    #                 }
    #             )
    #     return res
        

    # ============================================================
    # REJECT TIER
    # ============================================================
    def reject_tier(self):
        self.ensure_one()

        ctx = self.env.context

        # 1. First reject click on a payment → open the reject-options wizard
        if self._name == 'account.payment' and not ctx.get('reject_confirmed'):
            return {
                'name': _('Reject Payment'),
                'type': 'ir.actions.act_window',
                'res_model': 'payment.reject.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_payment_id': self.id,
                    # 'default_has_comment': has_comment,
                },
            }

        # Call the base implementation.
        #
        # If has_comment is enabled, the base method will return
        # the comment wizard action.
        res = super().reject_tier()

        # ========================================================
        # PRESERVE REVERSE ENCUMBRANCE CONTEXT
        # ========================================================
        #
        # PaymentRejectWizard sets:
        #
        #   reverse_encumbrance=True
        #
        # or:
        #
        #   reverse_encumbrance=False
        #
        # But the base _add_comment() creates a new context and
        # does not automatically preserve this value.
        #
        # So add it explicitly to the comment wizard context.
        #
        if isinstance(res, dict) and res.get('res_model') == 'comment.wizard':

            action_context = dict(res.get('context') or {})

            action_context['reverse_encumbrance'] = (
                self.env.context.get(
                    'reverse_encumbrance',
                    False,
                )
            )

            res['context'] = action_context

        return res

    # ============================================================
    # ACTUAL TIER REJECTION
    # ============================================================
    def _rejected_tier(self, reviews):
        self.ensure_one()

        # ========================================================
        # 1. LET BASE MODULE PERFORM THE REJECTION
        # ========================================================
        #
        # IMPORTANT:
        #
        # comment.wizard.add_comment() has already executed:
        #
        # self.review_ids.write({
        #     "comment": self.comment
        # })
        #
        # Therefore, when we reach this method, the comment is
        # already available in tier.review.comment.
        #
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)

        # ========================================================
        # 2. SET REJECTED SUB STATUS
        # ========================================================
        SubStatus = self.env['sub.status']
        for rec in self:
            if rec._name == "account.payment":
                rec._create_payment_history_entry(pending_reviews, status="rejected")
                rejected_sub_status = SubStatus.search([
                    ('status_type', '=', 'rejected'),
                    ('model_ids.model', '=', self._name),
                ], limit=1)
                if rejected_sub_status:
                    rec.sudo().write({
                        'sub_status_id': rejected_sub_status.id,
                    })

        # ========================================================
        # 3. FIND PAYMENT ORDER
        # ========================================================
        # payment_order = self.env['payment.order'].search([
        #     (
        #         'payment_request_line_ids.payment_request_id',
        #         '=',
        #         self.id,
        #     )
        # ], limit=1)

        # ========================================================
        # 4. REFRESH PAYMENT ORDER PAYMENT REQUESTS
        # ========================================================
        # if payment_order:
        #     payment_order.action_fetch_payment_requests(
        #         raise_if_empty=False
        #     )

        # ========================================================
        # 5. REVERSE ENCUMBRANCE NOTIFICATION
        if self.env.context.get('reverse_encumbrance'):
            bill = self.bill_id

            if bill and bill.create_uid:

                # ------------------------------------------------
                # Get the reviews involved in this rejection
                # ------------------------------------------------
                rejected_reviews = reviews or self.review_ids

                # ------------------------------------------------
                # Get the comment entered by the user
                # ------------------------------------------------
                rejection_comment = next(
                    (
                        review.comment
                        for review in rejected_reviews
                        if review.comment
                    ),
                    False,
                )


                # ------------------------------------------------
                # Main notification message
                # ------------------------------------------------
                message = _(
                    'Payment %(payment_no)s associated with Bill '
                    '%(bill_no)s has been rejected. Please reverse '
                    'the obligation and commitment created against '
                    'this bill.',
                    payment_no=self.name,
                    bill_no=bill.name,
                )

                # ------------------------------------------------
                # Add comment to notification
                # ------------------------------------------------
                if rejection_comment:
                    message += _(
                        '\n\nRejection Comment: %(comment)s',
                        comment=rejection_comment,
                    )

                creator_partner = bill.create_uid.partner_id

                # ------------------------------------------------
                # Make sure Bill creator is a follower
                # ------------------------------------------------
                if creator_partner not in bill.message_partner_ids:
                    bill.message_subscribe(
                        partner_ids=[creator_partner.id]
                    )

                # ------------------------------------------------
                # Chatter notification
                # ------------------------------------------------
                chatter_message = Markup(_(
                    'Payment %(payment_no)s associated with Bill '
                    '%(bill_no)s has been rejected. Please reverse '
                    'the obligation and commitment created against '
                    'this bill.',
                    payment_no=self.name,
                    bill_no=bill.name,
                ))

                if rejection_comment:
                    chatter_message += Markup(
                        '<br/><br/>'
                        '<strong>Rejection Reason:</strong><br/>%s<br/>'
                    ) % escape(rejection_comment)

                bill.message_post(
                    body=chatter_message,
                    subject=_('Payment Rejected'),
                    message_type='notification',
                    partner_ids=[creator_partner.id],
                )

                # ------------------------------------------------
                # Real-time browser notification
                # ------------------------------------------------
                self.env['bus.bus']._sendone(
                    creator_partner,
                    'simple_notification',
                    {
                        'title': _('Payment Rejected'),
                        'message': message,
                        'type': 'warning',
                        'sticky': True,
                    }
                )

        return res