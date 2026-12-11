from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    advance_budget_id = fields.Many2one(
        'advance.budget', string="Advance Budget"
    )
