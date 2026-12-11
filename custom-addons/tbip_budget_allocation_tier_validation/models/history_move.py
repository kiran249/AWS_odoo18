from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    budget_allocation_id=fields.Many2one('budget.allocation',string="Budget Allocation")

    