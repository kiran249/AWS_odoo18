from odoo import models, fields, api
from datetime import datetime
import pytz
from markupsafe import Markup


class TierReview(models.Model):
    _inherit = 'tier.review'

    assigned_datetime = fields.Datetime(string="Assigned Date")
    forwarded_user_id = fields.Many2one('res.users', string="Forwarded User")
    status = fields.Selection(
        selection_add=[("escalated", "Escalated")],
    )
    
    @api.model
    def _cron_escalate_reviews(self):
        now_utc = fields.Datetime.now()
    
        pending_reviews = self.search([
            ('status', '=', 'pending'),
            ('assigned_datetime', '!=', False),
            ('definition_id.review_escalation_ids', '!=', False),
        ])
        for review in pending_reviews:
            definition = review.definition_id
            rules_rs = definition.review_escalation_ids.sorted('sequence')
            rules = list(rules_rs)
            if not rules:
                continue
    
            user = review.definition_id.write_uid or self.env.user
            user_tz = pytz.timezone(user.tz or 'UTC')
    
            assigned_local = review.assigned_datetime.replace(
                tzinfo=pytz.UTC
            ).astimezone(user_tz)
    
            now_local = pytz.UTC.localize(now_utc).astimezone(user_tz)
            hours_passed = (now_local - assigned_local).total_seconds() / 3600.0
    
    
            # current_rule = next(
            #     (r for r in rules if r.user_id in review.reviewer_ids or r.user_id == review.forwarded_user_id),
            #     None
            # )

            current_rule = False

            if review.forwarded_user_id:
                current_rule = next(
                    (r for r in rules if r.user_id == review.forwarded_user_id),
                    False
                )

            if not current_rule and review.reviewer_ids:
                current_rule = next(
                    (r for r in rules if r.user_id == review.reviewer_ids[0]),
                    False
                )

            current_index = rules.index(current_rule) if current_rule else -1

            next_rule = rules[current_index + 1] if current_index + 1 < len(rules) else None
            if not next_rule:
                continue
    
            # rule_hours = next_rule.hours + (next_rule.days * 24)
            #
            # if hours_passed >= rule_hours:
            total_seconds = (
                (next_rule.days * 24 * 3600)
                + (next_rule.hours * 3600)
                + (next_rule.minutes * 60)
                + next_rule.seconds
            )
    
            elapsed_seconds = (now_local - assigned_local).total_seconds()
    
            if elapsed_seconds >= total_seconds:
                parent_record = self.env[review.model].browse(review.res_id)
                if not parent_record.exists():
                    continue
    
    
                current_reviewer = review.reviewer_ids[0] if review.reviewer_ids else self.env.user
    
    
                review_as_user = review.with_user(current_reviewer)
                parent_as_user = parent_record.with_user(current_reviewer)
    
                escalation_comment = next_rule.comment or ''
    
                comment_wizard = self.env['comment.wizard'].with_user(current_reviewer).sudo().create({
                    'res_id': parent_record.id,
                    'res_model': parent_record._name,
                    'review_ids': [(6, 0, [review.id])],
                    'comment': escalation_comment,
                    'validate_reject': 'forward',
                })
    
    
                forward_wizard = self.env['tier.validation.forward.wizard'].with_user(current_reviewer).with_context(
                    comment_id=comment_wizard.id, is_escalation=True
                ).sudo().create({
                    'res_model': parent_record._name,
                    'res_id': parent_record.id,
                    'forward_reviewer_id': next_rule.user_id.id,
                    'forward_description': 'Escalated to {}'.format(next_rule.user_id.name),
                    'has_comment': True,
                    'approve_sequence': True,
                })
    
    
                forward_wizard.add_forward()
                
                bus = self.env['bus.bus']                               
                next_partner = next_rule.user_id.partner_id
                if next_partner:
                    bus._sendone(
                        next_partner,
                        'record.updated',
                        {
                            'model': review.model,
                            'res_id': review.res_id,
                            'type': 'add_forward',
                        }
                    )
                                
                prev_partner = current_reviewer.partner_id
                if prev_partner and prev_partner != next_partner:
                    bus._sendone(
                        prev_partner,
                        'record.updated',
                        {
                            'model': review.model,
                            'res_id': review.res_id,
                            'type': 'add_forward',
                        }
                    )

                
                
                
                
    @api.depends("definition_id.approve_sequence", "status", "sequence")
    def _compute_can_review(self):
        reviews = self.filtered(lambda r: r.status in ("waiting", "pending"))
        reject_reviews = self.filtered(lambda r: r.status == "rejected")
        if not reviews:
            for r in self:
                r.can_review = r._can_review_value()
            return
        if reject_reviews:
            for r in reviews:
                if r.status == "pending":
                    r.status = "waiting"

            for r in self:
                r.can_review = r._can_review_value()
            return
        
        reviews = reviews.sorted(key=lambda r: r.sequence)
        first = reviews[0]
        others = reviews[1:]
        if others and first.status == "waiting" and any(r.status == "pending" for r in others):
            first.status = "pending"
            for r in others:
                if r.status == "pending":
                    r.status = "waiting"

        else:
            for r in reviews:
                if r == first:
                    if r.status == "waiting":
                        r.status = "pending"
                        if r.definition_id.notify_on_pending:
                            r._notify_pending_status(r)
                else:
                    if r.status == "pending":
                        r.status = "waiting"

        for r in self:
            r.can_review = r._can_review_value()
            
            
            
    
    def _notify_forwarded_reviews(self, reviews=None, forward_user=None):
        if not reviews:
            return
    
        review = reviews[0] if isinstance(reviews, (list, type(self))) and len(reviews) > 1 else reviews
        record = self.env[review.model].browse(review.res_id)
        if not record.exists():
            return
    
        if not forward_user:
            return
    
        partner_ids = forward_user.partner_id.ids
        if not partner_ids:
            return
    
        
        body = self._notify_forwarded_reviews_body([review])
    
        
        if review.model == "res.users":
            if hasattr(record, "partner_id") and record.partner_id:
                record.partner_id.sudo().message_post(
                    subtype_xmlid=self._get_forwarded_notification_subtype(),
                    body=body,
                    partner_ids=partner_ids,
                )
            return
    
       
        if hasattr(record, "message_post"):
            record.sudo().message_post(
                subtype_xmlid=self._get_forwarded_notification_subtype(),
                body=body,
                partner_ids=partner_ids,
            )
                
            
    
    # def _notify_forwarded_reviews_body(self, reviews):
    #     forwarded_by = self.env.user
    #     record = reviews[0].resource_ref
    #
    #     forwarded_by_link = (
    #         "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
    #         % (forwarded_by.id, forwarded_by.name)
    #     )
    #
    #     record_link = (
    #         "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
    #         % (record.id, record._name, record.display_name)
    #     )
    #
    #     body = self.env._(
    #         "The record (%s) has been forwarded by (%s).",
    #         record_link,
    #         forwarded_by_link,
    #     )
    #
    #     return Markup(body)
    
    def _notify_forwarded_reviews_body(self, reviews):
        forwarded_by = self.env.user
        review = reviews[0]
    
        record = self.env[review.model].browse(review.res_id)
    
        forwarded_by_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (forwarded_by.id, forwarded_by.display_name)
        )
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (record.id, record._name, record.display_name)
        )
    
        body = self.env._(
            "The record (%s) has been forwarded by (%s).",
            record_link,
            forwarded_by_link,
        )
    
        return Markup(body)

    
    
    
    def _get_forwarded_notification_subtype(self):
        return "tbip_user_tier_validation.mt_tier_validation_forwarded"
    

    
   
        
      
        
    
    
    
   
                
                
                
                
                
                
                
                    
                
    
                    
                    

                    
                    





   