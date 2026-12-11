from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    before_budget_approval = fields.Boolean(
        string='Before Budget Approval',
        store=True,
    )
