from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    budget_contingency_id=fields.Many2one('budget.contingency',string="Budget Contingency")

    