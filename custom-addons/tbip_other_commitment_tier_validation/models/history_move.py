from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    other_commitment_id=fields.Many2one('other.commitment',string="Other Commitment")

    