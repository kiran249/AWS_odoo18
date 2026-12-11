from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import json


class AccountAccount(models.Model):
    _inherit = "account.account"

    opening_balance_adjustment = fields.Boolean(string="Is Opening Balance Adjustment", help='This is an opening balance adjustment account')
    is_supplimentary = fields.Boolean(string="Is Supplimentary", help='This is an Supplimentary account')
    