from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    list_view_banner_config_id=fields.Many2one('list.view.banner.config',string="List View Banner")

    