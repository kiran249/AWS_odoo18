from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    cheque_book_id=fields.Many2one('cheque.book',string="Cheque Book")

    