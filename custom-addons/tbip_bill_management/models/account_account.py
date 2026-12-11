from odoo import fields, models

class AccountAccount(models.Model):
    _inherit = "account.account"

    is_revenue = fields.Boolean(string="Is Revenue")