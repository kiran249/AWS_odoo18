from odoo import api, models, fields,_, SUPERUSER_ID
from markupsafe import Markup

class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"
    


    
    def _validate_tier(self, reviews):
        valid_user_reviews = reviews.filtered(
            lambda r: r.status == "pending" and self.env.user in r.reviewer_ids
        )
    
        if not valid_user_reviews:
            return False
    
        pending_review_ids = valid_user_reviews.ids
        res = super()._validate_tier(reviews)
    
        for rec in self:
            if rec._name != "res.users":
                continue
    
            approved_now = self.env['tier.review'].browse(pending_review_ids).filtered(
                lambda r: r.status == "approved")
               
            if approved_now:
                rec._create_user_history_entry(approved_now, status="approved")
    
            if rec.sub_status_id and not (rec.sub_status_id.status_type== 'new' or rec.sub_status_id.status_type == 'edit'):
                rec._notify_user_approved(approved_now)
            else:
                if approved_now:
                    rec._notify_approved_reviews(approved_now)
    
        return res

   
    
    
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "res.users":
                rec._create_user_history_entry(pending_reviews, status="rejected")
            
            if pending_reviews:
                rec._notify_rejected_reviews(pending_reviews)

        return res


    def _create_user_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'user_id': rec.id,  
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
                
    
                               
    def _create_user_history_entry_request(self):        
        self.ensure_one()
    
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
    
        self.move_history_ids.create({
            "user_id": self.id, 
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
    
    
    
    
    def request_validation(self):
        res = super().request_validation()
        for rec in self:
            if rec._name == "res.users":                
                linked = rec._get_linked_reviews()                
                rec.review_ids |= linked
                    
                rec._create_user_history_entry_request()    
                if rec.state not in ("pending_approval", "active"):
                    rec.sudo().write({"state": "pending_approval"})
                    
                if rec.sub_status_id and not (
                    rec.sub_status_id.status_type == 'new' or rec.sub_status_id.status_type == 'edit'):
                    rec._notify_user_approval_request()
                
                else:
                    rec._notify_user_approval_request_normal()
                     
        return res
    
    
    def _notify_user_approval_request_normal(self):
        self.ensure_one()
    
        review = self.env["tier.review"].search([
            ("model", "=", self._name),
            ("res_id", "=", self.id),
        ], order="sequence asc", limit=1)
    
        if not review:
            return
    
        partner_ids = review.mapped("reviewer_ids.partner_id").ids
        if not partner_ids:
            return
    
        partner = self.partner_id
        if not partner:
            return
    
        partner.sudo().message_post(
            subtype_xmlid=self._get_request_notification_subtype(),
            body=self._notify_user_approval_request_body_normal(),
            partner_ids=partner_ids,
        )
        
    def _notify_user_approval_request_body_normal(self):
        self.ensure_one()
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (self.id, self._name, self.display_name)
        )
    
        body = self.env._(
            "The record %(record)s has been requested for approval.",
            record=record_link,
        )
    
        return Markup(body)
    
    
           
    def _notify_user_approval_request(self):
        self.ensure_one()
    
        review = self.env["tier.review"].search([
            ("model", "=", self._name),
            ("res_id", "=", self.id),
        ], order="sequence asc", limit=1)
    
        if not review:
            return
    
        partner_ids = review.mapped("reviewer_ids.partner_id").ids
        if not partner_ids:
            return
    
        partner = self.partner_id
        if not partner:
            return
    
        partner.sudo().message_post(
            subtype_xmlid=self._get_request_notification_subtype(),
            body=self._notify_user_approval_request_body(),
            partner_ids=partner_ids,
        )
        
    
    
    def _notify_user_approval_request_body(self):
        self.ensure_one()
    
        sub_status = self.sub_status_id.display_name if self.sub_status_id else ""
        model_name = self._description or self._name
    
        user_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (self.id, self.display_name)
        )
    
        body = self.env._(
            "Approval Request to %(sub_status)s %(model)s %(user)s",
            sub_status=sub_status,
            model=model_name,
            user=user_link,
        )
    
        return Markup(body)
        
    
    
    
    def _notify_user_approved_body(self, reviews):
        self.ensure_one()
    
        approved_by = self.env.user
        user_record = self
    
        approved_by_name = approved_by.display_name
        sub_status = self.sub_status_id.display_name if self.sub_status_id else ""
    
        user_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (user_record.id, user_record.display_name)
        )
    
        body = self.env._(
            "%(approved_by)s approved the request to %(sub_status)s user %(user)s.<br/>"
            "Please review the request to %(sub_status)s user %(user)s.",
            approved_by=approved_by_name,
            sub_status=sub_status.lower(),
            user=user_link,
        )
    
        return Markup(body)

    
    
    
    def _notify_user_approved(self,reviews):
        if not reviews:
            return
    
        review = reviews[0]    
        record = self.env[review.model].browse(review.res_id)
           
        next_review = self.env["tier.review"].search([
            ("model", "=", review.model),
            ("res_id", "=", review.res_id),
            ("sequence", ">", review.sequence),
        ], order="sequence asc", limit=1)
       
        if not next_review:
            return
    
        partner_ids = next_review.mapped("reviewer_ids.partner_id").ids
        if not partner_ids:
            return
            
        if review.model == "res.users":
            partners = record.partner_id
            if not partners:
                return
    
            partners.sudo().message_post(
                subtype_xmlid=self._get_approved_notification_subtype(),
                body=self._notify_user_approved_body(reviews),
                partner_ids=partner_ids,
            )
            return
    
        if hasattr(record, "message_post"):
            record.sudo().message_post(
                subtype_xmlid=self._get_approved_notification_subtype(),
                body=self._notify_user_approved_body(reviews),
                partner_ids=partner_ids,
            )



    def _get_linked_reviews(self):
        self.ensure_one()
        return self.env['tier.review'].search([
            ('model', '=', 'res.users'),
            ('res_id', '=', self.id),
        ])
        

    
    # def restart_validation(self):
    #     res = super().restart_validation()
    #
    #     model_rec = self.env['ir.model'].search(
    #         [('model', '=', self._name)], limit=1
    #     )
    #
    #     new_sub_status = False
    #     if model_rec:
    #         new_sub_status = self.env['sub.status'].search([
    #             ('is_edit', '=', True),
    #             ('model_ids', 'in', model_rec.id)
    #         ], limit=1)
    #
    #     for rec in self:
    #         if rec._name == "res.users":
    #             rec._create_user_history_entry_restart()
    #
    #             if rec.state != "new":
    #                 rec.sudo().write({"state": "new"})
    #             if rec.id not in (1, 2):
    #                 rec.with_user(SUPERUSER_ID).write({
    #                     'password': rec.password,
    #                     'new_password': rec.password
    #                 })
    #
    #             if new_sub_status and rec.sub_status_id != new_sub_status:
    #                 rec.sudo().write({
    #                     'sub_status_id': new_sub_status.id
    #                 })
    #                 if rec.active == False:
    #                     rec.sudo().write({'active': True})
    #                     if rec.partner_id:
    #                         rec.partner_id.sudo().write({'active': True})
    #
    #     return res
    
    def restart_validation(self):
        res = super().restart_validation()
    
        model_rec = self.env['ir.model'].search(
            [('model', '=', self._name)], limit=1
        )
    
        new_sub_status = False
        if model_rec:
            new_sub_status = self.env['sub.status'].search([
                ('status_type', '=', 'edit'),
                ('model_ids', 'in', [model_rec.id]),
            ], limit=1)
    
        for rec in self:
            if rec._name != "res.users":
                continue
    
            rec._create_user_history_entry_restart()
    
            values = {}
            if rec.state != "new":
                values["state"] = "new"
            if new_sub_status and rec.sub_status_id != new_sub_status:
                values["sub_status_id"] = new_sub_status.id
    
            if values:
                rec.sudo().write(values)
    
           
            if rec.id not in (1, 2):
                rec.with_user(SUPERUSER_ID).write({
                    'password': rec.password,
                    'new_password': rec.password
                })
    
            
            if not rec.active:
                rec.sudo().write({'active': True})
    
            if rec.partner_id:
                partner_values = {'active': True}
    
                
                if rec.partner_id.state != 'draft':
                    partner_values['state'] = 'draft'
    
                partner_model = self.env['ir.model'].search(
                    [('model', '=', 'res.partner')], limit=1
                )
                partner_sub_status = self.env['sub.status'].search([
                    ('status_type', '=', 'edit'),
                    ('model_ids', 'in', [partner_model.id]),
                ], limit=1)
    
                if partner_sub_status:
                    partner_values['sub_status_id'] = partner_sub_status.id
    
                rec.partner_id.sudo().write(partner_values)
    
        return res

        
        
    def _create_user_history_entry_restart(self):      
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "user_id": self.id,  
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })
        
    
    
    # def _forward_tier(self, reviews):    
    #     to_be_forwarded = reviews.filtered(
    #         lambda r: r.status == "pending"
    #         and self.env.user in r.reviewer_ids
    #     )
    #
    #     res = super()._forward_tier(reviews)
    #
    #     for rec in self:
    #         if rec._name == "res.users" and to_be_forwarded:
    #             rec._create_forward_history_entry_user(to_be_forwarded)
    #
    #     return res
    
    # def _get_forwarded_user(self):
    #     ForwardWizard = self.env['tier.validation.forward.wizard']
    #     wizard = ForwardWizard.search(
    #         [
    #             ('res_id', '=', self.id),
    #             ('res_model', '=', self._name),
    #         ],
    #         order='id desc',
    #         limit=1
    #     )
    #     return wizard.forward_reviewer_id if wizard else False
    
    

    
    
    # def _create_forward_history_entry_user(self, reviews):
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
    #                 'user_id': rec.id,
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
                
    
   
    
    def _notify_approved_reviews(self, reviews):
        if not reviews:
            return
    
        review = reviews[0]    
        record = self.env[review.model].browse(review.res_id)
           
        next_review = self.env["tier.review"].search([
            ("model", "=", review.model),
            ("res_id", "=", review.res_id),
            ("sequence", ">", review.sequence),
        ], order="sequence asc", limit=1)
       
        if not next_review:
            return
    
        partner_ids = next_review.mapped("reviewer_ids.partner_id").ids
        if not partner_ids:
            return
            
        if review.model == "res.users":
            partners = record.partner_id
            if not partners:
                return
    
            partners.sudo().message_post(
                subtype_xmlid=self._get_approved_notification_subtype(),
                body=self._notify_approved_reviews_body(reviews),
                partner_ids=partner_ids,
            )
            return
    
        if hasattr(record, "message_post"):
            record.sudo().message_post(
                subtype_xmlid=self._get_approved_notification_subtype(),
                body=self._notify_approved_reviews_body(reviews),
                partner_ids=partner_ids,
            )
            
            
    
    def _notify_rejected_reviews(self, reviews):
        if not reviews:
            return
    
        review = reviews[0]
        record = self.env[review.model].browse(review.res_id)
    
        #all reviewers from review table
        all_reviews = self.env["tier.review"].search([
            ("model", "=", review.model),
            ("res_id", "=", review.res_id),
        ])
    
        partner_ids = all_reviews.mapped("reviewer_ids.partner_id").ids
        if not partner_ids:
            return
    
       
        if review.model == "res.users":
            record.partner_id.sudo().message_post(
                subtype_xmlid=self._get_rejected_notification_subtype(),
                body=self._notify_rejected_reviews_body(reviews),
                partner_ids=partner_ids,
            )
            return
    
        
        if hasattr(record, "message_post"):
            record.sudo().message_post(
                subtype_xmlid=self._get_rejected_notification_subtype(),
                body=self._notify_rejected_reviews_body(reviews),
                partner_ids=partner_ids,
            )
            
            
    
    
    
    
    
    def _notify_approved_reviews_body(self, reviews):
        approved_by = self.env.user

        review = reviews[0]
        record = self.env[review.model].browse(review.res_id)
    
        approved_by_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (approved_by.id, approved_by.name)
        )
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (record.id, record._name, record.display_name)
        )
    
        body = self.env._(
            "The record (%s) has been approved by (%s).",
            record_link,
            approved_by_link,
        )
    
        return Markup(body)
    
    
    
    
    def _notify_rejected_reviews_body(self, reviews):
        self.ensure_one()
    
        review = reviews[0]
        rejected_by = self.env.user
    
        
        record = self.env[review.model].browse(review.res_id)
    
        rejected_by_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (rejected_by.id, rejected_by.display_name)
        )
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (record.id, record._name, record.display_name)
        )
    
        body = self.env._(
            "The record (%s) has been rejected by (%s).",
            record_link,
            rejected_by_link,
        )
    
        return Markup(body)

    
    
    
    
    
    def _get_approved_notification_subtype(self):
        return "tbip_user_tier_validation.mt_tier_validation_approved"
    
    def _get_rejected_notification_subtype(self):
        return "tbip_user_tier_validation.mt_tier_validation_rejected"
    
    def _get_request_notification_subtype(self):
        return "tbip_user_tier_validation.mt_tier_validation_request"
    
    
    
    

    
    
    
    
    
    
    
                
   
    
   