# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models, api, _


class ValidationReturnWizard(models.TransientModel):
    _name = "tier.validation.return.wizard"
    _description = "Return Wizard"

    res_model = fields.Char()
    res_id = fields.Integer()
    return_reviewer_id = fields.Many2one(
        comodel_name="res.users",
        string="Return To",
        required=True,
    )
    return_description = fields.Char()
    has_comment = fields.Boolean(string="Allow Comment", default=True)
    approve_sequence = fields.Boolean(
        string="Approve by sequence",
        default=True,
    )


    return_domain = fields.Char(
        compute="compute_return_domain",
        store=False
    )

    
    
    @api.depends('return_reviewer_id')
    def compute_return_domain(self):
        for wizard in self:
            wizard.return_domain = '[("id", "in", [])]'
    
            active_model = wizard.env.context.get("active_model")
            active_id = wizard.env.context.get("active_id")
    
            if not active_model or not active_id:
                continue
    
            active_record = wizard.env[active_model].browse(active_id)
    
            review_lines = active_record.review_ids.filtered(
                lambda r: r.status == "approved"
            ).sorted("sequence")
    
            reviewers = []
            for rec in review_lines:
                user = rec.reviewer_id
                if not user:
                    continue
    
                
                if user.id == wizard.env.user.id:
                    break
    
                
                if (
                    user.state == 'active'
                    and user.sub_status_id
                    and user.sub_status_id.status_type == 'active'
                ):
                    reviewers.append(user.id)
    
            if reviewers:
                wizard.return_domain = '[("id", "in", %s)]' % reviewers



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
    #     now = fields.Datetime.now()
    #     current_user = self.env.user
    #     local_dt = fields.Datetime.context_timestamp(self, now)
    #     comment = _("Returned by %s on %s") % (
    #         current_user.name,
    #         fields.Datetime.to_string(local_dt),
    #     )
    #
    #     target_line.write({"status": "pending","assigned_datetime": now,"returned_to_user_id": self.return_reviewer_id.id,"comment": comment,"name": self.return_description})
    #
    #     between_lines = review_lines.filtered(
    #         lambda r: target_seq < r.sequence < current_seq and r.status != 'forwarded'
    #     )
    #     between_lines.write({"status": "waiting","assigned_datetime": now,})
    #
    #     current_line.write({"status": "waiting","assigned_datetime": now,})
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
    
    
    def add_return(self):
        self.ensure_one()

        MODEL_FIELD_MAP = {
            'account.move': 'move_id',
            'account.payment': 'payment_id',
            'res.partner': 'partner_id',
            'res.users': 'user_id',
            'budget.budget': 'budget_id',
            'cash.plan': 'cash_id',
            'hr.employee': 'employee_id',
            'purchase.order':'purchase_id',
            'po.requisition':'po_requisition_id',
            'procurement.plan':'procurement_plan_id',
            'purchase.requisition':'purchase_requisition_id'
        }

        active_model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")

        if not active_model or not active_id:
            return

        record = self.env[active_model].browse(active_id)
        review_lines = record.review_ids.sorted("sequence")

        target_reviewer_id = self.return_reviewer_id.id
        current_user_id = self.env.user.id

        target_line = review_lines.filtered(
            lambda r: r.reviewer_id.id == target_reviewer_id and r.status != "forwarded"
        )
        if not target_line:
            return

        current_line = review_lines.filtered(
            lambda r: r.reviewer_id.id == current_user_id
            and r.status == "pending"
            and r.status != "forwarded"
        )
        if not current_line:
            return

        target_seq = target_line.sequence
        current_seq = current_line.sequence

        now = fields.Datetime.now()
        current_user = self.env.user
        local_dt = fields.Datetime.context_timestamp(self, now)

        comment = _("Returned by %s on %s") % (
            current_user.name,
            fields.Datetime.to_string(local_dt),
        )

        
        target_line.write({
            "status": "pending",
            "assigned_datetime": now,
            "returned_to_user_id": self.return_reviewer_id.id,
            "comment": comment,
            "name": self.return_description,
            "done_by":current_user
        })

        between_lines = review_lines.filtered(
            lambda r: target_seq < r.sequence < current_seq and r.status != "forwarded"
        )
        between_lines.write({
            "status": "waiting",
            "assigned_datetime": now,
        })

        current_line.write({
            "status": "waiting",
            "assigned_datetime": now,
        })

        
        if hasattr(self, "message_subscribe"):
            self.message_subscribe(
                partner_ids=target_line.mapped("reviewer_ids")
                .mapped("partner_id")
                .ids,
                subtype_ids=self.env.ref(
                    record._get_returned_notification_subtype(target_line)
                ).ids,
            )

        for review in target_line:
            rec = self.env[review.model].browse(review.res_id)
            rec._notify_returned_reviews(target_line)
            rec._notify_requester_on_return(target_line) 

        
        # relation_field = MODEL_FIELD_MAP.get(active_model)
        # if relation_field:
        #     for line in target_line:
        #         record._create_return_history_entry(line, relation_field)

        relation_field = record._get_history_relation_field(active_model)
        if relation_field:
            for line in target_line:
                record._create_return_history_entry(line, relation_field)

        

   