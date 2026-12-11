from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    cash_release_t1_adjustment_id=fields.Many2one('cash.release.t1.adjustment',string="Cash Release t2")

    