from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    consolidated_cash_plan_id=fields.Many2one('consolidated.cash.plan',string="Consolidated Cash Plan")

    