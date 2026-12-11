from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    government_guarantee_id=fields.Many2one('government.guarantee',string="Government Guarantee")

    