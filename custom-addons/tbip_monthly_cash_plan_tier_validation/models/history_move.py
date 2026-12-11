from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    monthly_cash_plan_id=fields.Many2one('monthly.cash.plan',string="Monthly Cash Plan")

    