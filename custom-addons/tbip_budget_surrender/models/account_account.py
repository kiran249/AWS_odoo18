from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import json


class AccountAccount(models.Model):
    _inherit = "account.account"

    is_surrender = fields.Boolean(string="Is Undistributed", help='This is a surrender account')
    # opening_balance_adjustment = fields.Boolean(string="Is Opening Balance Adjustment", help='This is an opening balance adjustment account')
