from odoo import fields, models, api, _


class ValidationReturnWizard(models.TransientModel):
    _inherit = "tier.validation.return.wizard"
   
    
    def add_return(self):
        res = super().add_return()

        MODEL_FIELD_MAP = {
            'po.requisition': 'po_requisition_id',
            'procurement.plan': 'procurement_plan_id',
            'purchase.requisition': 'purchase_requisition_id',
        }

        active_model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")

        if active_model and active_id:
            relation_field = MODEL_FIELD_MAP.get(active_model)
            if relation_field:
                record = self.env[active_model].browse(active_id)
                if record.exists():
                    target_line = record.review_ids.filtered(
                        lambda r: r.reviewer_id.id == self.return_reviewer_id.id
                        and r.status != "forwarded"
                    )[:1]

                    if target_line:
                        record._create_return_history_entry(
                            target_line, relation_field
                        )

        return res


    # def add_return(self):
    #     self.ensure_one()
    #
    #     active_model = self.env.context.get("active_model")
    #     active_id = self.env.context.get("active_id")
    #
    #     if not active_model or not active_id:
    #         return
    #
    #     record = self.env[active_model].browse(active_id)
    #     review_lines = record.review_ids.sorted("sequence")
    #
    #     target_reviewer_id = self.return_reviewer_id.id
    #     current_user_id = self.env.user.id
    #
    #     target_line = review_lines.filtered(lambda r: r.reviewer_id.id == target_reviewer_id and r.status != "forwarded")
    #     if not target_line:
    #         return
    #
    #     current_line = review_lines.filtered(lambda r: r.reviewer_id.id == current_user_id and r.status == "pending" and r.status != "forwarded")
    #     if not current_line:
    #         return
    #
    #     target_seq = target_line.sequence
    #     current_seq = current_line.sequence
    #
    #     target_line.write({"status": "pending"})
    #
    #     between_lines = review_lines.filtered(
    #         lambda r: target_seq < r.sequence < current_seq
    #     )
    #     between_lines.write({"status": "waiting"})
    #
    #     current_line.write({"status": "waiting"})
    #     if target_line:
    #         subscribe = "message_subscribe"
    #         if hasattr(self, subscribe):
    #             getattr(self, subscribe)(
    #                 partner_ids=target_line.mapped("reviewer_ids")
    #                 .mapped("partner_id")
    #                 .ids,
    #                 subtype_ids=self.env.ref(
    #                     record._get_returned_notification_subtype(target_line)
    #                 ).ids,
    #             )
    #         for review in target_line:
    #             rec = self.env[review.model].browse(review.res_id)
    #             rec._notify_returned_reviews(target_line)
    #
    #
    #     MODEL_FIELD_MAP = {
    #         'account.move': 'move_id',
    #         'account.payment': 'payment_id',
    #         'res.partner': 'partner_id',
    #         'res.users': 'user_id',
    #         'budget.budget':'budget_id',
    #         'cash.plan': 'cash_id'
    #     }
    #
    #     relation_field = MODEL_FIELD_MAP.get(active_model)
    #     if relation_field:
    #         record._create_return_history_entry(target_line, relation_field)
            

        # for rec in self:
        #     if active_model == "account.move":
        #         record._create_return_history_entry(target_line)
        #     if active_model == "account.payment":
        #         record._create_return_payment_history_entry(target_line)
        #     if active_model == "res.partner":
        #         record._create_return_partner_history_entry(target_line)


   