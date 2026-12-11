
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    is_contingency = fields.Boolean(
        string='Contingency Entry',
        index=True
    )

    is_surrender = fields.Boolean(
        string='Undistributed Entry',
        index=True
    )

    budget_adjustment_id = fields.Many2one(
        'budget.adjustment.t1',
        string='Budget Adjustment'
    )

    budget_planning_id = fields.Many2one(
        'budget.planning',
        string='Budget Planning'
    )

    budget_variable_type = fields.Selection([
        ('surrender', 'Undistributed'),
        ('contingency', 'Contingency'),
        ('reserve', 'Reserve'),
    ])