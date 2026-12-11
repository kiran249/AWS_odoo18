from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    annual_cash_plan_id=fields.Many2one('annual.cash.plan',string="Annual Cash Plan")

    