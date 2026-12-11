from odoo import _, fields, models
from odoo.exceptions import UserError


class PaymentCancelWizard(models.TransientModel):
    _name = 'payment.cancel.wizard'
    _description = 'Payment Cancellation Wizard'

    payment_id = fields.Many2one('account.payment', required=True, ondelete='cascade')
    reason = fields.Text(string="Reason for Cancellation")

    def _apply_reason(self):
        # push the dialog's reason into the existing field on the payment
        self.payment_id.cancellation_reason = self.reason

    def action_cancel_only(self):
        self.ensure_one()
        self._apply_reason()
        self.payment_id.action_payment_cancel()
        return {'type': 'ir.actions.act_window_close'}

    def action_cancel_and_notify(self):
        self.ensure_one()
        if not self.reason:
            raise UserError(_("Please enter a reason before cancelling and notifying the spending unit."))
        self._apply_reason()
        self.payment_id.action_cancel_and_notify()
        return {'type': 'ir.actions.act_window_close'}