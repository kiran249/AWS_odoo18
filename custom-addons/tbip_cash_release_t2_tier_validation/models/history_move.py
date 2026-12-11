from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    cash_release_t2_id=fields.Many2one('cash.release.t2',string="Cash Release t2")

    