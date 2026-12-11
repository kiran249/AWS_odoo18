from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    budget_distribution_id=fields.Many2one('budget.distribution.t1',string="Budget Distribution T1")

    