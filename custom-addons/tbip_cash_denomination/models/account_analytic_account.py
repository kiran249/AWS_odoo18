from odoo import _, api, fields, models

class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    allow_cash_payment_mode = fields.Boolean(
        string="Allow Cash Payment Mode",
        help="If enabled, payment requests for this organisation may use a cash "
             "payment mode (payment mode = cash).",
    )