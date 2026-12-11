from odoo import _, fields, models


class ValidationUnholdWizard(models.TransientModel):
    _name = "tier.validation.unhold.wizard"
    _description = "Un Hold Wizard"

    res_model = fields.Char()
    res_id = fields.Integer()

    unhold_description = fields.Char()

    has_comment = fields.Boolean(
        string="Allow Comment",
        default=True,
    )

    approve_sequence = fields.Boolean(
        string="Approve by sequence",
        default=True,
    )

    def remove_hold(self):
        self.ensure_one()

        # MODEL_FIELD_MAP = {
        #     "account.move": "move_id",
        #     "account.payment": "payment_id",
        #     "res.partner": "partner_id",
        #     "res.users": "user_id",
        #     "budget.budget": "budget_id",
        #     "cash.plan": "cash_id",
        #     "hr.employee": "employee_id",
        #     "purchase.order": "purchase_id",
        #     "po.requisition": "po_requisition_id",
        #     "procurement.plan": "procurement_plan_id",
        #     "purchase.requisition": "purchase_requisition_id",
        # }

        active_model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")

        if not active_model or not active_id:
            return

        record = self.env[active_model].browse(active_id)

        current_line = record.review_ids.filtered(
            lambda r: r.status == "hold"
            and self.env.user in r.reviewer_ids
        )

        if not current_line:
            return

        now = fields.Datetime.now()

        current_line.write({
            "status": "pending",
            "assigned_datetime": False,
            "reviewed_date": now,
            "done_by": self.env.user,
            "hold_comment": False,
            "name": current_line.definition_id.name,
        })

        if hasattr(record, "message_subscribe"):
            record.message_subscribe(
                partner_ids=current_line.mapped("reviewer_ids")
                .mapped("partner_id")
                .ids,
                subtype_ids=self.env.ref(
                    record._get_unhold_notification_subtype()
                ).ids,
            )

        record._notify_unhold_reviews(current_line)
        record._notify_requester_on_unhold(current_line, reason=self.unhold_description) 

        # relation_field = MODEL_FIELD_MAP.get(active_model)

        relation_field = False

        for field_name, field in self.env["history.move"]._fields.items():
            if (
                field.type == "many2one"
                and field.comodel_name == record._name
            ):
                relation_field = field_name
                break

        if relation_field:
            record._create_unhold_history_entry(
                current_line,
                relation_field,
            )

        return {"type": "ir.actions.act_window_close"}