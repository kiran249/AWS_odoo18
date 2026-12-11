from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    budget_surrender_id=fields.Many2one('budget.surrender',string="Budget Surrender")

    