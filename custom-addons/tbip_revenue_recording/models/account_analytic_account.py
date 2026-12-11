from odoo import fields, models


class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    is_zero_balance = fields.Boolean(
        string='Zero Balance'
    )

    source_of_fund = fields.Boolean(
        related="plan_id.source_of_fund",
        readonly=True,
    )

    