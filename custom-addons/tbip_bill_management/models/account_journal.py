from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    is_treasury = fields.Boolean(string="Central Treasury")
    is_smart_cash = fields.Boolean(string="Smart Cash")