from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    budget_strategic_ceiling_id=fields.Many2one('budget.strategic.ceiling',string="Budget Strategic ceiling")

    