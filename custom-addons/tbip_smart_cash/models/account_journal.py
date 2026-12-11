from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = "account.journal"



    financial_limit = fields.Monetary(string="Financial Limit",currency_field="currency_id",help="Defines the maximum authorized amount that can be used through this Smart Cash journal.")
       


   