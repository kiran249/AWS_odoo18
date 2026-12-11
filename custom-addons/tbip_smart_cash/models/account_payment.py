from odoo import models, fields


class AccountPayment(models.Model):
    _inherit = 'account.payment'


    smart_cash_bill_id = fields.Many2one("account.move", copy=False, index=True) 