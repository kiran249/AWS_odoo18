from odoo import api, fields, models


class BudgetDistributionT1Line(models.Model):
    _inherit = 'budget.distribution.t1.line'

    adjusted_amount = fields.Monetary(
        string='Budget Adjustments',
        currency_field='currency_id',
        copy=False,
    )
    revised_distribution = fields.Monetary(
        string='Revised Distribution',
        compute='_compute_revised_distribution',
        store=True,
        currency_field='currency_id',
        help='Final Distribution after applying the Adjusted Amount '
             '(Final Distribution + Adjusted Amount).',
    )
    is_revised = fields.Boolean(
        string='Revised',
        compute='_compute_revised_distribution',
        store=True,
        help='True when this line received a budget adjustment. Used to show '
             'only the revised rows.',
    )

    old_adjustment_amount = fields.Monetary(
        string='Old Adjustment Amount',
        currency_field='currency_id',
        )

    @api.depends('approved_distribution', 'adjusted_amount', 'old_adjustment_amount')
    def _compute_revised_distribution(self):
        for line in self:
            line.revised_distribution = (
                (line.approved_distribution or 0.0)
                + (line.old_adjustment_amount or 0.0)
                + (line.adjusted_amount or 0.0)
            )
            line.is_revised = bool(line.adjusted_amount)


class BudgetDistributionT1(models.Model):
    _inherit = 'budget.distribution.t1'

    adjustment_id = fields.Many2one(
        'budget.adjustment',
        string='Budget Adjustment',
        readonly=True,
        copy=False,
        help='The approved Budget Adjustment that produced this revision.',
    )
    adjustment_t1_id = fields.Many2one(
        'budget.adjustment.t1',
        string='Budget Adjustment T1',
        readonly=True,
        copy=False,
        help='The approved Budget Adjustment T1 that produced this revision.',
    )
