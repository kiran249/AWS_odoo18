from odoo import fields, models


class PaymentOrder(models.Model):
    _inherit = "payment.order"

    is_smart_cash = fields.Boolean(
        string="Smart Cash",
        default=False,
    )