from odoo import api, fields, models


class BudgetPlanLine(models.Model):
    _name = 'budget.plan.line'
    _description = 'Budget Plan Line'
    _order = 'row_sequence, column_sequence'

    plan_id = fields.Many2one(
        comodel_name='budget.plan',
        string='Budget Plan',
        required=True,
        ondelete='cascade',
        index=True,
    )
    row_item_id = fields.Many2one(
        comodel_name='budget.row.item',
        string='Row Item',
        required=True,
        ondelete='restrict',
    )
    column_id = fields.Many2one(
        comodel_name='budget.column',
        string='Column',
        required=True,
        ondelete='restrict',
    )
    amount = fields.Float(string='Amount', default=0.0)
    is_computed = fields.Boolean(
        related='row_item_id.is_computed',
        store=True,
    )
    row_sequence = fields.Integer(
        related='row_item_id.sequence',
        store=True,
    )
    column_sequence = fields.Integer(
        related='column_id.sequence',
        store=True,
    )
