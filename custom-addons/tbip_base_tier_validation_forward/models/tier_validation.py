# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    can_forward = fields.Boolean(compute="_compute_can_forward")

    def _compute_can_forward(self):
        for rec in self:
            if not rec.can_review:
                rec.can_forward = False
                continue
            sequences = self._get_sequences_to_approve(self.env.user)
            reviews = rec.review_ids.filtered(
                lambda review, sequences=sequences: review.sequence in sequences
            )
            definitions = reviews.mapped("definition_id")
            rec.can_forward = True in definitions.mapped("has_forward")

    def _validated_states(self):
        res = super()._validated_states()
        res.append("forwarded")
        return res

    def _get_forwarded_notification_subtype(self):
        return "tbip_base_tier_validation.mt_tier_validation_forwarded"

    def forward_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(lambda r: r.sequence in sequences)
        ctx = self._add_comment("forward", reviews)["context"]
        comment = (
            self.env["comment.wizard"].with_context(**ctx).create({"comment": "/"})
        )
        wizard = self.env.ref("tbip_base_tier_validation_forward.view_forward_wizard")
        return {
            "name": self.env._("Forward"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "tier.validation.forward.wizard",
            "views": [(wizard.id, "form")],
            "view_id": wizard.id,
            "target": "new",
            "context": {
                "default_res_id": self.id,
                "default_res_model": self._name,
                "comment_id": comment.id,
            },
        }

    # def _forward_tier(self, tiers=False):
    #     self.ensure_one()
    #     tier_reviews = tiers or self.review_ids
    #     user_reviews = tier_reviews.filtered(
    #         lambda review: review.status != "approved"
    #         and (self.env.user in review.reviewer_ids)
    #     )
    #     user_reviews.write(
    #         {
    #             "status": "forwarded",
    #             "done_by": self.env.user.id,
    #             "reviewed_date": fields.Datetime.now(),
    #         }
    #     )
    #     for review in user_reviews:
    #         rec = self.env[review.model].browse(review.res_id)
    #
    #         rec._create_forward_history_entry(review,self._get_history_relation_field(review.model))
    #         rec._notify_forwarded_reviews()
    
    def _forward_tier(self, tiers=False):
        self.ensure_one()
        tier_reviews = tiers or self.review_ids
    
        user_reviews = tier_reviews.filtered(
            lambda review: review.status != "approved"
            and (self.env.user in review.reviewer_ids)
        )
    
        
        status = "escalated" if self.env.context.get("is_escalation") else "forwarded"
    
        user_reviews.write(
            {
                "status": status,
                "done_by": self.env.user.id,
                "reviewed_date": fields.Datetime.now(),
            }
        )
    
        for review in user_reviews:
            rec = self.env[review.model].browse(review.res_id)
    

            rec._create_forward_history_entry(
                review,
                self._get_history_relation_field(review.model)
            )

            rec._notify_forwarded_reviews()

        self._notify_requester_on_forward(user_reviews)

            
    
    # def _get_history_relation_field(self, model):
    #     MODEL_FIELD_MAP = {
    #         'account.move': 'move_id',
    #         'account.payment': 'payment_id',
    #         'res.partner': 'partner_id',
    #         'res.users': 'user_id',
    #         'budget.budget': 'budget_id',
    #         'cash.plan': 'cash_id',
    #         'hr.employee': 'employee_id',
    #         'purchase.order':'purchase_id',
    #         'po.requisition':'po_requisition_id',
    #         'procurement.plan':'procurement_plan_id',
    #         'purchase.requisition':'purchase_requisition_id'
    #     }
    #     return MODEL_FIELD_MAP.get(model)


    def _notify_forwarded_reviews(self):
        post = "message_post"
        if hasattr(self, post):
            # Notify state change
            getattr(self, post)(
                subtype_xmlid=self._get_forwarded_notification_subtype(),
                body=self._notify_forwarded_reviews_body(),
            )

    def _notify_forwarded_reviews_body(self):
        has_comment = self.review_ids.filtered(
            lambda review: (self.env.user in review.reviewer_ids) and review.comment
        )
        if has_comment:
            comment = has_comment.mapped("comment")[0]
            return self.env._(
                "A review was forwarded from %(user_name)s %(comment)s",
                user_name=self.env.user.name,
                comment=comment,
            )
        return self.env._(
            "A review was forwarded by %(user_name)s.", user_name=self.env.user.name
        )

    def _notify_requester_on_forward(self, forwarded_reviews):
        self.ensure_one()
        if not forwarded_reviews:
            return
        from_user = self.env.user
        to_user = self._get_forwarded_to_user(forwarded_reviews)
        is_escalation = self.env.context.get("is_escalation")
        subject = self._notify_requester_on_forward_subject(is_escalation)
        body = self._notify_requester_on_forward_body(
            forwarded_reviews, from_user, to_user, is_escalation
        )
        self._send_requester_notification(subject, body)
    

    def _get_forwarded_to_user(self, forwarded_reviews):
        """Resolve the user the review was forwarded to.

        Priority:
        1. `forwarded_to_user_id` in context (set by the forward wizard).
        2. Current reviewer_ids on the review, excluding the acting user.
        Returns an empty res.users recordset if it can't be determined.
        """
        to_user_id = self.env.context.get("forwarded_to_user_id")
        if to_user_id:
            return self.env["res.users"].browse(to_user_id).exists()
        remaining = forwarded_reviews.mapped("reviewer_ids") - self.env.user
        return remaining[:1]

    def _notify_requester_on_forward_subject(self, is_escalation):
        action = self.env._("escalated") if is_escalation else self.env._("forwarded")
        return self.env._(
            "Your request has been %(action)s: %(record)s",
            action=action,
            record=self.display_name,
        )

    def _notify_requester_on_forward_body(
            self, forwarded_reviews, from_user, to_user, is_escalation
    ):
        action = self.env._("escalated") if is_escalation else self.env._("forwarded")
        to_text = self.env._(" to %s") % to_user.name if to_user else ""

        # Strip the ">> Name" wizard prefix from comments
        raw_comments = forwarded_reviews.filtered("comment").mapped("comment")
        clean_comments = []
        for c in raw_comments:
            c = (c or "").strip()
            if c.startswith(">>"):
                parts = c.split("\n", 1)
                c = parts[1].strip() if len(parts) > 1 else ""
            if c:
                clean_comments.append(c)

        if clean_comments:
            return self.env._(
                "Your request on %(record)s has been %(action)s by %(from_user)s%(to_text)s. "
                "Comment: %(comment)s",
                record=self.display_name,
                action=action,
                from_user=from_user.name,
                to_text=to_text,
                comment=clean_comments[0],
            )
        return self.env._(
            "Your request on %(record)s has been %(action)s by %(from_user)s%(to_text)s.",
            record=self.display_name,
            action=action,
            from_user=from_user.name,
            to_text=to_text,
        )
        
    
    def _create_forward_history_entry(self, reviews, relation_field):
        """
        Generic forward history creator
    
        :param reviews: tier.validation.review recordset
        :param relation_field: string field name (move_id / payment_id / partner_id)
        """
        ForwardWizard = self.env['tier.validation.forward.wizard']
    
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped('sequence')
            next_sequence = max(existing_sequences or [0]) + 1
    
            forward_wizard = ForwardWizard.search(
                [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
                order='id desc',
                limit=1
            )
    
            forward_user = forward_wizard.forward_reviewer_id.id if forward_wizard else False
            status = 'escalated' if self.env.context.get('is_escalation') else 'forwarded'
    
            for review in reviews:
                rec.move_history_ids.create({
                    relation_field: rec.id,   
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': status,
                    'todo_by': forward_user,
                    'done_by': self.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': review.comment,
                })
                next_sequence += 1

