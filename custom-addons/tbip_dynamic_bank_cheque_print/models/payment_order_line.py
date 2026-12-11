from odoo import _, fields, models
from odoo.exceptions import UserError


class PaymentOrderLine(models.Model):
    _inherit = 'payment.order.line'

    can_print_cheque = fields.Boolean(compute='_compute_can_print_cheque')
    cheque_print_status = fields.Selection(
        [('not_printed', 'Not Printed'), ('printed', 'Printed')],
        string='Cheque Print Status', default='not_printed', readonly=True, copy=False,
        help="Set to Printed once the cheque of this line has been printed.")

    def _get_cheque_payment(self):
        """The account.payment (Payment Request) this line stands for."""
        self.ensure_one()
        for fname in ('payment_request_id', 'payment_id'):
            field = self._fields.get(fname)
            if field and field.type == 'many2one' and field.comodel_name == 'account.payment':
                return self[fname]
        return self.env['account.payment']

    def _compute_can_print_cheque(self):
        for line in self:
            payment = line._get_cheque_payment()
            line.can_print_cheque = bool(
                line.payment_state == 'issued'
                and payment
                and payment.cheque_leaf_id
                and payment.payment_type != 'inbound'
            )

    def action_open_cheque_wizard(self):
        """Print the cheque of the related payment, with the same wizard as on the payment."""
        self.ensure_one()
        if self.payment_state != 'issued':
            raise UserError(_("The cheque can only be printed when the payment is Issued."))
        payment = self._get_cheque_payment()
        if not payment:
            raise UserError(_("This line has no related payment."))
        action = payment.action_open_cheque_wizard()
        action['context']['default_payment_order_line_id'] = self.id
        return action