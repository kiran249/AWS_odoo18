from odoo import fields, models

class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    is_mof = fields.Boolean(string='Is MoF', default=False)
