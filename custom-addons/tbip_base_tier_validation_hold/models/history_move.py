from odoo import api, fields, models

class HistoryMove(models.Model):
    _inherit = "history.move"
        
    status = fields.Selection(
        selection_add=[("on_hold", "On Hold"),("un_hold", "Un Hold")],
    )