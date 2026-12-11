from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    allow_cash_payment_mode = fields.Boolean(
        string="Allow Cash Payment Mode",
        help="If enabled, payments to this vendor may use a cash payment "
             "mode (payment mode = cash).",
    )