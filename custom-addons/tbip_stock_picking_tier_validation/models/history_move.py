from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    stock_picking_id = fields.Many2one('stock.picking',string="Stock Picking")

    