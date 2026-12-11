from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    public_deposit_id=fields.Many2one('public.deposit',string="Public Deposit")

    