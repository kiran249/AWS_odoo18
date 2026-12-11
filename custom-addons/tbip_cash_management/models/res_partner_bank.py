from odoo import fields, models

class ResPartnerBank(models.Model):
    _inherit = 'res.partner.bank'

    analytic_account_id = fields.Many2one(
        'account.analytic.account',
        string='Account Holding Entity',
    )
    account_type = fields.Selection(related="bank_id.account_type", readonly=False, string='Account Type')
    branch_name = fields.Char(string='Bank Branch')