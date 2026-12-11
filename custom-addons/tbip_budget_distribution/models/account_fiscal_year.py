from odoo import api, fields, models


class AccountFiscalYear(models.Model):
    _inherit = 'account.fiscal.year'

    budget_ids = fields.One2many(
        'approved.budget',
        'fiscal_year_id',
        string='Budgets',
    )
    is_budget_approved = fields.Boolean(
        string='Budget Approved',
        compute='_compute_is_budget_approved',
        store=True,
    )

    @api.depends('budget_ids.state')
    def _compute_is_budget_approved(self):
        for fy in self:
            fy.is_budget_approved = any(
                b.state == 'approved' for b in fy.budget_ids
            )