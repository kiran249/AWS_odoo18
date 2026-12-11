from odoo import api, fields, models, _
from odoo.exceptions import UserError

class AccountMove(models.Model):
    _inherit = "account.move"

    cheque_no = fields.Char(string="Cheque No", copy=False)
    cheque_date = fields.Date(string="Cheque Date", copy=False)             