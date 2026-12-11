from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import json


class AccountAccount(models.Model):
    _inherit = "account.account"

    is_contingency = fields.Boolean(string="Is Contingency", help='This is a contingency account')
    is_emergency = fields.Boolean(string="Is Emergency", help='This is an emergency account')