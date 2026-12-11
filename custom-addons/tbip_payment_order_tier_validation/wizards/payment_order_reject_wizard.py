from odoo import api, fields, models, _

class PaymentOrderRejectWizard(models.TransientModel):
    _name = "payment.order.reject.wizard"
    _description = "Reject Payment Order — scope choice"

    order_id = fields.Many2one("payment.order", required=True, ondelete="cascade")
    reject_scope = fields.Selection([
        ("order_only", "Reject the order only"),
        ("order_and_bills", "Reject the order and return its bills for correction"),
    ], string="What should be rejected?", required=True, default="order_only")
    reason = fields.Text("Reason")

    def action_confirm(self):
        self.ensure_one()
        order = self.order_id
        if self.reject_scope == "order_and_bills":
            order._reject_lines_and_return_bills(reason=self.reason)
        # then run the normal tier rejection (which moves the order to draft)
        return order.with_context(reject_confirmed=True).reject_tier()