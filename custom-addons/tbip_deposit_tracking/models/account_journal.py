from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    is_revenue_conversion_journal = fields.Boolean(string="Revenue Conversion",help="Use this journal for Public Deposit Revenue Conversion entries.")