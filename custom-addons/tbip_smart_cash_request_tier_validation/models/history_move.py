from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    smart_cash_request_id=fields.Many2one('smart.cash.request',string="Smart Cash Request")

    