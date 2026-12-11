from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    monthly_consolidated_cash_plan_id=fields.Many2one('monthly.consolidated.cash.plan',string="Monthly Consolidated Cash Plan")

    