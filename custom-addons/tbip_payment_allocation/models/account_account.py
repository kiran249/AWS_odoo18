from odoo import models, fields

class AccountAccount(models.Model):
    _inherit = 'account.account'

    discount_account = fields.Boolean(string='DIscount Account',help="If this boolean is enabled, the journal entry label will be automatically set to Discount for this account.")
   