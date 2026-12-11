from odoo import api, fields, models


class BudgetLines(models.Model):
    _inherit = 'budget.lines'

    savings_amount = fields.Monetary(
        string='Savings Amount',
        currency_field='currency_id',
    )

    @api.model_create_multi
    def create(self, vals_list):
        # When budget.lines are created during a savings-origin allocation
        # approval, the savings amount is passed via context (single value,
        # since such allocations have exactly one line). Apply it unless an
        # explicit value is already provided.
        savings_amount = self.env.context.get('savings_line_amount')
        if savings_amount is not None:
            for vals in vals_list:
                vals.setdefault('savings_amount', savings_amount)
        return super().create(vals_list)
