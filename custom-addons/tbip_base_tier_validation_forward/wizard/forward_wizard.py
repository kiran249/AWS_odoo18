# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ValidationForwardWizard(models.TransientModel):
    _name = "tier.validation.forward.wizard"
    _description = "Forward Wizard"

    res_model = fields.Char()
    res_id = fields.Integer()
    forward_reviewer_id = fields.Many2one(
        comodel_name="res.users",
        string="Next Reviewer",
        required=True,
    )
    forward_description = fields.Char()
    has_comment = fields.Boolean(string="Allow Comment", default=True)
    approve_sequence = fields.Boolean(
        string="Approve by sequence",
        default=True,
    )

        
    # def add_forward(self):
    #     """Add extra step, with specific reviewer"""
    #     self.ensure_one()
    #     rec = self.env[self.res_model].browse(self.res_id)
    #     prev_comment = self.env["comment.wizard"].browse(self._context.get("comment_id"))
    #
    #     prev_comment.write({
    #         "comment": self.env._(
    #             ">> %(reviewer)s", reviewer=self.forward_reviewer_id.display_name
    #         )
    #     })
    #
    #     prev_reviews = prev_comment.add_comment()
    #
    #     # get definition_id from the last review that was forwarded
    #     definition_id = prev_reviews and prev_reviews[-1].definition_id.id or False
    #
    #     review_vals = {
    #         "model": rec._name,
    #         "res_id": rec.id,
    #         "sequence": max(prev_reviews.mapped("sequence")) + 0.1,
    #         "requested_by": self.env.uid,
    #     }
    #     if definition_id:
    #         review_vals["definition_id"] = definition_id
    #
    #     review = self.env["tier.review"].create(review_vals)
    #
    #     # Because following fields are readonly, we need to write after create
    #     review.write({
    #         "name": self.forward_description,
    #         "review_type": "individual",
    #         "reviewer_id": self.forward_reviewer_id.id,
    #         "has_comment": self.has_comment,
    #         "approve_sequence": self.approve_sequence,
    #     })
    #
    #     rec.invalidate_recordset()
    #     rec.review_ids._compute_can_review()
    
    
    
    def add_forward(self):
        self.ensure_one()
        rec = self.env[self.res_model].browse(self.res_id)
        prev_comment = self.env["comment.wizard"].browse(self._context.get("comment_id"))
    
        escalation = bool(self._context.get("is_escalation"))
    
        if not escalation:
            prev_comment.comment = ">> {}".format(
                self.forward_reviewer_id.display_name
            )
    
        
        if prev_comment.review_ids:
            prev_comment.review_ids = prev_comment.review_ids[-1:]
    
        prev_reviews = prev_comment.with_context(
            forwarded_to_user_id=self.forward_reviewer_id.id,
        ).add_comment()
    
        definition_id = prev_reviews and prev_reviews[-1].definition_id.id or False
    
        next_sequence = (
            max(prev_reviews.mapped("sequence")) + 0.1
            if prev_reviews else 1
        )
    
        review_vals = {
            "model": rec._name,
            "res_id": rec.id,
            "sequence": next_sequence,
            "requested_by": self.env.uid,
        }
        if not escalation:
            review_vals["forwarded_user_id"] = self.env.uid
        if definition_id:
            review_vals["definition_id"] = definition_id
    
        review = self.env["tier.review"].create(review_vals)
    
        review.write({
            "name": self.forward_description,
            "review_type": "individual",
            "reviewer_id": self.forward_reviewer_id.id,
            "has_comment": self.has_comment,
            "approve_sequence": self.approve_sequence,
            "assigned_datetime": fields.Datetime.now(),
        })
    
        rec.invalidate_recordset()
        rec.review_ids._compute_can_review()
    
        # review._notify_forwarded_reviews(
        #     reviews=review,
        #     forward_user=self.forward_reviewer_id
        # )
        # review._delegate_return_reviews(review)

