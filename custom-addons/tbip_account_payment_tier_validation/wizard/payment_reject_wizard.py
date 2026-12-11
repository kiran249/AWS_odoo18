from odoo import fields, models


class PaymentRejectWizard(models.TransientModel):
    _name = "payment.reject.wizard"
    _description = "Payment Rejection Confirmation"

    # payment_order_id = fields.Many2one(
    #     comodel_name="payment.order",
    #     required=True,
    #     ondelete="cascade",
    # )
    payment_id = fields.Many2one(
        comodel_name="account.payment",
        required=True,
        ondelete="cascade",
    )

    def action_reject_and_reverse(self):
        self.ensure_one()
        return self.payment_id.with_context(
            reject_confirmed=True, reverse_encumbrance=True
        ).reject_tier()

    def action_reject_only(self):
        self.ensure_one()
        return self.payment_id.with_context(
            reject_confirmed=True, reverse_encumbrance=False
        ).reject_tier()
        