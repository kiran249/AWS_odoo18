# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models, api, _
from markupsafe import Markup


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    can_return = fields.Boolean(compute="_compute_can_return")

    def _compute_can_return(self):
        for rec in self:
            if not rec.can_review:
                rec.can_return = False
                continue
            sequences = self._get_sequences_to_approve(self.env.user)
            reviews = rec.review_ids.filtered(
                lambda review, sequences=sequences: review.sequence in sequences
            )
            definitions = reviews.mapped("definition_id")
            rec.can_return = True in definitions.mapped("has_return")


    def _validated_states(self):
        res = super()._validated_states()
        res.append("returned")
        return res

    def return_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(lambda r: r.sequence in sequences)
        ctx = self._add_comment("Return", reviews)["context"]
        comment = (
            self.env["comment.wizard"].with_context(**ctx).create({"comment": "/"})
        )
        wizard = self.env.ref("tbip_base_tier_validation_return.view_return_wizard")
        return {
            "name": self.env._("Return"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "tier.validation.return.wizard",
            "views": [(wizard.id, "form")],
            "view_id": wizard.id,
            "target": "new",
            "context": {
                "default_res_id": self.id,
                "default_res_model": self._name,
                "comment_id": comment.id,
            },
        }
    
    
    def _get_returned_notification_subtype(self):
        return "tbip_base_tier_validation_return.mt_tier_validation_returned"

    
    
    
    def _notify_returned_reviews(self, target_line):
        if self._name == "res.users":
            partners = self.mapped("partner_id")
            if not partners:
                return
    
            partners.sudo().message_post(
                subtype_xmlid=self._get_returned_notification_subtype(),
                body=self._notify_returned_reviews_body(target_line),
                partner_ids=target_line.mapped(
                    "reviewer_id.partner_id"
                ).ids,
            )
            return
    
       
        if not hasattr(self, "message_post"):
            return
    
        self.sudo().message_post(
            subtype_xmlid=self._get_returned_notification_subtype(),
            body=self._notify_returned_reviews_body(target_line),
            partner_ids=target_line.mapped(
                "reviewer_id.partner_id"
            ).ids,
        )

    
    
    def _notify_returned_reviews_body(self, target_line):
        returned_to_user = target_line.returned_to_user_id
        returned_by_user = self.env.user
    
        returned_to_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (returned_to_user.id, returned_to_user.name)
        )
        returned_by_link = (
            "<a href='/web#id=%d&model=res.users&view_type=form'>%s</a>"
            % (returned_by_user.id, returned_by_user.name)
        )
    
        record = self.env[target_line.model].browse(target_line.res_id)
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (record.id, record._name, record.display_name)
        )
    
        body = self.env._(
            "A review was returned to (%s) by (%s). To open the record (%s).",
            returned_to_link,
            returned_by_link,
            record_link,
        )
    
        return Markup(body)
    
    
    def _create_return_history_entry(self, reviews, relation_field):
        """
        Generic return history creator

        :param reviews: tier.validation.review recordset
        :param relation_field: string field name (move_id / partner_id / payment_id)
        """
        ReturnWizard = self.env['tier.validation.return.wizard']

        for rec in self:
            existing_sequences = rec.move_history_ids.mapped('sequence')
            next_sequence = max(existing_sequences or [0]) + 1

            return_wizard = ReturnWizard.search(
                [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
                order='id desc',
                limit=1
            )

            return_user = return_wizard.return_reviewer_id.id if return_wizard else False
            return_comment = return_wizard.return_description or ''

            for review in reviews:
                last_history = rec.move_history_ids and rec.move_history_ids[-1]
                if last_history and last_history.status == 'returned':
                    continue
                
                values = {
                    relation_field: rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': 'returned',
                    'todo_by': return_user,
                    'done_by': self.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': return_comment,
                }

                rec.move_history_ids.create(values)
                next_sequence += 1

    def _notify_requester_on_return(self, target_line):
        self.ensure_one()
        if not target_line:
            return
        from_user = self.env.user
        to_user = target_line[:1].returned_to_user_id
        subject = self._notify_requester_on_return_subject()
        body = self._notify_requester_on_return_body(target_line, from_user, to_user)
        self._send_requester_notification(subject, body)

    def _notify_requester_on_return_subject(self):
        return self.env._("Your request has been returned: %s") % self.display_name

    def _notify_requester_on_return_body(self, target_line, from_user, to_user):
        reasons = target_line.filtered("name").mapped("name")
        to_text = self.env._(" to %s") % to_user.name if to_user else ""
        if reasons:
            return self.env._(
                "Your request on %(record)s has been returned by %(from_user)s%(to_text)s. "
                "Reason: %(reason)s",
                record=self.display_name,
                from_user=from_user.name,
                to_text=to_text,
                reason=reasons[0],
            )
        return self.env._(
            "Your request on %(record)s has been returned by %(from_user)s%(to_text)s.",
            record=self.display_name,
            from_user=from_user.name,
            to_text=to_text,
        )
            
            


        