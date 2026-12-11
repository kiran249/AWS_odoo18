from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    borrowing_limit_id=fields.Many2one('borrowing.limit',string="Borrowing Limit")

    