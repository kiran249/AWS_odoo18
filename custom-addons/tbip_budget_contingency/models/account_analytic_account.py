from odoo import fields, models

class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    is_contingency_fund = fields.Boolean(string='Is Contingency Fund')
    is_emergency_fund = fields.Boolean(string='Is Emergency Fund')
