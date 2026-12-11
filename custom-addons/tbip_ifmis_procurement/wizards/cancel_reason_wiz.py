from odoo import models, fields, _


class CancelReasonWizard(models.TransientModel):
    _name = "cancel.reason.wizard"
    _description = "Cancellation Reason Wizard"
    
    

    res_model = fields.Char()
    res_id = fields.Integer()
    plan_id = fields.Many2one("procurement.plan")
    reason = fields.Text("Reason")
    message = fields.Text("Message")
    comment=fields.Text(string="Comment")



    
    # def action_confirm(self):
    #     self.ensure_one()
    #
    #     record = self.env[self.res_model].browse(self.res_id)
    #     record.write({
    #     "cancel_reason": self.message
    #     })
    #
    #     reviews = record.review_ids.filtered(
    #         lambda r: r.status == "pending" and self.env.user in r.reviewer_ids
    #     )
    #
    #     if not reviews:
    #         return {"type": "ir.actions.act_window_close"}
    #
    #     review = reviews[:1]
    #     if review.definition_id.has_comment:
    #         return {
    #             "type": "ir.actions.act_window",
    #             "name": _("Add Comment"),
    #             "res_model": "comment.wizard",
    #             "view_mode": "form",
    #             "target": "new",
    #             "context": {
    #                 "default_res_model": record._name,
    #                 "default_res_id": record.id,
    #                 "default_review_ids": [(6, 0, reviews.ids)],
    #                 "default_validate_reject": "validate",
    #             },
    #         }
    #
    #
    #     record._validate_tier(reviews)
    #     record._update_counter({"review_deleted": True})
    #
    #     return {"type": "ir.actions.act_window_close"}
    
    def action_confirm(self):
        self.ensure_one()

        record = self.env[self.res_model].browse(self.res_id)
        # record.write({
        #     "cancel_message": self.message
        # })
        
        if self.comment:
            record.message_post(body=_("Comment: %s") % self.comment)

        
        reviews = record.review_ids.filtered(
            lambda r: r.status == "pending_approval" and self.env.user in r.reviewer_ids
        )

        
        if not reviews:
            return {"type": "ir.actions.act_window_close"}

        
        record._validate_tier(reviews)
        record._update_counter({"review_deleted": True})

        return {"type": "ir.actions.act_window_close"}
    
        

       