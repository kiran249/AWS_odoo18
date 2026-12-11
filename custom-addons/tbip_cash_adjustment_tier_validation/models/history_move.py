from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    cash_limit_adjustment_id=fields.Many2one('cash.limit.adjustment',string="Cash Limit Adjusment")

    