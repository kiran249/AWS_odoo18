from odoo import fields, models, api, _
from markupsafe import Markup


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    can_hold = fields.Boolean(compute="_compute_can_hold")
    can_unhold = fields.Boolean(compute="_compute_can_unhold")

    def _get_sequences_to_approve(self, user):
        self.ensure_one()

        if self.review_ids.filtered(lambda r: r.status == "hold"):
            return []

        return super()._get_sequences_to_approve(user)

    validation_status = fields.Selection(
        selection_add=[("hold", "On Hold")],
    )

    @api.depends("review_ids", "review_ids.status")
    def _compute_validation_status(self):
        validated_states = self._validated_states()
        rejected_states = self._rejected_states()

        for item in self:
            reviews = item.review_ids

            any_hold = any(reviews.filtered(lambda r: r.status == "hold"))
            any_rejected = any(reviews.filtered(lambda r: r.status in rejected_states))
            any_pending = any(reviews.filtered(lambda r: r.status == "pending"))
            any_waiting = any(reviews.filtered(lambda r: r.status == "waiting"))

            if reviews and all(r.status in validated_states for r in reviews):
                item.validation_status = "validated"
            elif any_hold:
                item.validation_status = "hold"
            elif any_rejected:
                item.validation_status = "rejected"
            elif any_pending:
                item.validation_status = "pending"
            elif any_waiting:
                item.validation_status = "waiting"
            else:
                item.validation_status = "no"

    def _compute_can_hold(self):
        for rec in self:
            if not rec.can_review:
                rec.can_hold = False
                continue
            sequences = self._get_sequences_to_approve(self.env.user)
            reviews = rec.review_ids.filtered(
                lambda review, sequences=sequences: review.sequence in sequences
            )
            definitions = reviews.mapped("definition_id")
            rec.can_hold = True in definitions.mapped("has_hold")

    @api.depends("review_ids.status")
    def _compute_can_unhold(self):
        user = self.env.user

        for rec in self:
            reviews = rec.review_ids.filtered(
                lambda r: r.status == "hold" and user in r.reviewer_ids
            )

            if not reviews:
                rec.can_unhold = False
                continue

            rec.can_unhold = any(reviews.mapped("definition_id.has_hold"))


    def _validated_states(self):
        res = super()._validated_states()
        res.append("on_hold")
        return res

    def hold_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(lambda r: r.sequence in sequences)
        ctx = self._add_comment("On Hold", reviews)["context"]
        comment = (
            self.env["comment.wizard"].with_context(**ctx).create({"comment": "/"})
        )
        wizard = self.env.ref("tbip_base_tier_validation_hold.view_on_hold_wizard")
        return {
            "name": self.env._("On Hold"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "tier.validation.hold.wizard",
            "views": [(wizard.id, "form")],
            "view_id": wizard.id,
            "target": "new",
            "context": {
                "default_res_id": self.id,
                "default_res_model": self._name,
                "comment_id": comment.id,
            },
        }
    


    def unhold_tier(self):
        self.ensure_one()

        sequences = self._get_sequences_to_approve(self.env.user)

        reviews = self.review_ids.filtered(
            lambda r: r.status == "hold"
            and self.env.user in r.reviewer_ids
        )

        ctx = self._add_comment("Un Hold", reviews)["context"]

        comment = self.env["comment.wizard"].with_context(**ctx).create(
            {"comment": "/"}
        )

        wizard = self.env.ref(
            "tbip_base_tier_validation_hold.view_unhold_wizard"
        )

        return {
            "name": _("Un Hold"),
            "type": "ir.actions.act_window",
            "res_model": "tier.validation.unhold.wizard",
            "view_mode": "form",
            "views": [(wizard.id, "form")],
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "comment_id": comment.id,
            },
        }
    
    
    def _get_hold_notification_subtype(self):
        return "tbip_base_tier_validation_hold.mt_tier_validation_onhold"
    
    def _get_unhold_notification_subtype(self):
        return "tbip_base_tier_validation_hold.mt_tier_validation_unhold"

    
    
    
    def _notify_hold_reviews(self, target_line):
        if self._name == "res.users":
            partners = self.mapped("partner_id")
            if not partners:
                return
    
            partners.sudo().message_post(
                subtype_xmlid=self._get_hold_notification_subtype(),
                body=self._notify_hold_reviews_body(target_line),
                partner_ids=target_line.mapped(
                    "reviewer_id.partner_id"
                ).ids,
            )
            return
    
       
        if not hasattr(self, "message_post"):
            return
        
        partners = (
            self.review_ids
            .mapped("reviewer_id.partner_id")
            .filtered(lambda p: p != self.env.user.partner_id)
        )
    
        self.sudo().message_post(
            subtype_xmlid=self._get_hold_notification_subtype(),
            body=self._notify_hold_reviews_body(target_line),
            partner_ids=partners.ids,
        )



    def _notify_unhold_reviews(self, target_line):
        if self._name == "res.users":
            partners = self.mapped("partner_id")
            if not partners:
                return
    
            partners.sudo().message_post(
                subtype_xmlid=self._get_unhold_notification_subtype(),
                body=self._notify_unhold_reviews_body(target_line)
            )
            return
    
       
        if not hasattr(self, "message_post"):
            return
        
        partners = (
            self.review_ids
            .mapped("reviewer_id.partner_id")
            .filtered(lambda p: p != self.env.user.partner_id)
        )
    
        self.sudo().message_post(
            subtype_xmlid=self._get_unhold_notification_subtype(),
            body=self._notify_unhold_reviews_body(target_line),
            partner_ids=partners.ids
        )

    
    
    def _notify_hold_reviews_body(self, target_line):
        record = self.env[target_line.model].browse(target_line.res_id)
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (record.id, record._name, record.display_name)
        )

        body = self.env._(
                    "The record has been put on hold. "
                    "To open the record, %s.",
                ) % record_link
    
        return Markup(body)
    


    def _notify_unhold_reviews_body(self, target_line):
        record = self.env[target_line.model].browse(target_line.res_id)
    
        record_link = (
            "<a href='/web#id=%d&model=%s&view_type=form'>%s</a>"
            % (record.id, record._name, record.display_name)
        )
    

        body = self.env._(
                    "The record has been unholded. "
                    "To open the record, %s.",
                ) % record_link
    
        return Markup(body)
    
    
    def _create_hold_history_entry(self, reviews, relation_field):
        hold_wizard = self.env['tier.validation.hold.wizard']

        for rec in self:
            existing_sequences = rec.move_history_ids.mapped('sequence')
            next_sequence = max(existing_sequences or [0]) + 1

            wizard_for_hold = hold_wizard .search(
                [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
                order='id desc',
                limit=1
            )

            hold_comment = wizard_for_hold.hold_description or ''

            for review in reviews:
                last_history = rec.move_history_ids and rec.move_history_ids[-1]
                if last_history and last_history.status == 'on_hold':
                    continue
                
                values = {
                    relation_field: rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': 'on_hold',
                    'todo_by': '',
                    'done_by': self.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': hold_comment,
                }

                rec.move_history_ids.create(values)
                next_sequence += 1


    def _create_unhold_history_entry(self, reviews, relation_field):
        unhold_wizard = self.env['tier.validation.unhold.wizard']

        for rec in self:
            existing_sequences = rec.move_history_ids.mapped('sequence')
            next_sequence = max(existing_sequences or [0]) + 1

            wizard_for_unhold = unhold_wizard .search(
                [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
                order='id desc',
                limit=1
            )

            unhold_comment = wizard_for_unhold.unhold_description or ''

            for review in reviews:
                last_history = rec.move_history_ids and rec.move_history_ids[-1]
                if last_history and last_history.status == 'un_hold':
                    continue
                
                values = {
                    relation_field: rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': 'un_hold',
                    'todo_by': '',
                    'done_by': self.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': unhold_comment,
                }

                rec.move_history_ids.create(values)
                next_sequence += 1

    def _notify_requester_on_hold(self, target_line, reason=None):
        self.ensure_one()
        if not target_line:
            return
        from_user = self.env.user
        subject = self._notify_requester_on_hold_subject()
        body = self._notify_requester_on_hold_body(from_user, reason)
        self._send_requester_notification(subject, body)

    def _notify_requester_on_hold_subject(self):
        return self.env._("Your request has been put on hold: %s") % self.display_name

    def _notify_requester_on_hold_body(self, from_user, reason):
        if reason:
            return self.env._(
                "Your request on %(record)s has been put on hold by %(from_user)s. "
                "Reason: %(reason)s",
                record=self.display_name,
                from_user=from_user.name,
                reason=reason,
            )
        return self.env._(
            "Your request on %(record)s has been put on hold by %(from_user)s.",
            record=self.display_name,
            from_user=from_user.name,
        )

    def _notify_requester_on_unhold(self, target_line, reason=None):
        self.ensure_one()
        if not target_line:
            return
        from_user = self.env.user
        subject = self._notify_requester_on_unhold_subject()
        body = self._notify_requester_on_unhold_body(from_user, reason)
        self._send_requester_notification(subject, body)

    def _notify_requester_on_unhold_subject(self):
        return self.env._("Hold has been lifted on your request: %s") % self.display_name

    def _notify_requester_on_unhold_body(self, from_user, reason):
        if reason:
            return self.env._(
                "The hold on your request %(record)s has been lifted by %(from_user)s. "
                "Note: %(reason)s",
                record=self.display_name,
                from_user=from_user.name,
                reason=reason,
            )
        return self.env._(
            "The hold on your request %(record)s has been lifted by %(from_user)s.",
            record=self.display_name,
            from_user=from_user.name,
        )
