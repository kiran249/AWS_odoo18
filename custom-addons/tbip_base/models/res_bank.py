from odoo import models, fields


class ResBank(models.Model):
    _inherit = 'res.bank'

    account_type = fields.Selection([
        ('savings', 'Savings Account'),
        ('current', 'Current Account'),
        ('salary', 'Salary Account'),
        ('fixed_deposit', 'Fixed Deposit'),
        ('loan', 'Loan Account'),
    ], string='Account Type')

    branch_code = fields.Char(string='Branch Code')