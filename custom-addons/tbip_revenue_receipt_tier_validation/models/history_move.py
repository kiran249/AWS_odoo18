from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    revenue_receipt_id=fields.Many2one('revenue.receipt',string="Revenue Receipt")

    