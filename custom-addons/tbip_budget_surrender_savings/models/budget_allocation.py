from odoo import fields, models


class BudgetAllocation(models.Model):
    _inherit = 'budget.allocation'

    surrender_savings_id = fields.Many2one(
        'budget.surrender.savings',
        string='Source Surrender Savings',
        ondelete='set null',
        copy=False,
        help='The Budget Surrender Savings record this allocation was '
             'generated from on approval.',
    )


class BudgetAllocationLine(models.Model):
    _inherit = 'budget.allocation.line'

    savings_amount = fields.Monetary(
        string='Savings Amount',
        currency_field='currency_id',
        help='Amount acceptable for saving carried from the source surrender '
             'savings line.',
    )


class AllocatedLine(models.Model):
    _inherit = 'allocated.line'

    savings_amount = fields.Monetary(
        string='Savings Amount',
        currency_field='currency_id',
        help='Amount acceptable for saving carried from the source surrender '
             'savings line.',
    )

