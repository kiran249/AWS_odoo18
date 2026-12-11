from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountAccount(models.Model):
    _inherit = "account.account"
    
    # system_defined = fields.Boolean(string="System Defined", help='This is system defined account')
    