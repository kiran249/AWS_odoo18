from odoo import fields, models


class BudgetColumn(models.Model):
    _name = 'budget.column'
    _description = 'Budget Column'
    _order = 'sequence, id'

    name = fields.Char(string='Name')
    code = fields.Char(string='Code', help='Short code e.g. Y1, Y2, Q1', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    budget_plan_type_id = fields.Many2one(
        comodel_name='budget.plan.type',
        string='Budget Type',
        required=True,
        ondelete='cascade',
        index=True,
    )
    active = fields.Boolean(default=True)
