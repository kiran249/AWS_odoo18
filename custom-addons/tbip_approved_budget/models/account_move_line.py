from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _prepare_analytic_distribution_line(
        self, distribution, account_ids, distribution_on_each_plan
    ):
        vals = super()._prepare_analytic_distribution_line(
            distribution, account_ids, distribution_on_each_plan
        )
        # Only for debit entries
        before_budget_approval = False
        if self.debit > 0:
            fiscal_year = self.env['account.fiscal.year'].search([
                ('date_from', '<=', self.date),
                ('date_to', '>=', self.date),
            ], limit=1)
            if fiscal_year:
                budget_distribution = self.env['budget.budget'].search([
                    ('fiscal_year_id', '=', fiscal_year.id),
                ], limit=1)

                if budget_distribution and budget_distribution.state != 'approved':
                    before_budget_approval = True
        vals.update({
            'before_budget_approval': before_budget_approval,
        })

        return vals