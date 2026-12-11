from odoo import fields, models


class BudgetType(models.Model):
    _inherit = 'budget.type'

    show_in = fields.Selection(
        selection_add=[('advance_budget', 'Advance Budget')],
        ondelete={'advance_budget': 'set null'},
    )
