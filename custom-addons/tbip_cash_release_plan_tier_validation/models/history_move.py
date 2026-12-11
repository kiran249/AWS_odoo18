from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    cash_id=fields.Many2one('cash.plan',string="Cash Plan")

    