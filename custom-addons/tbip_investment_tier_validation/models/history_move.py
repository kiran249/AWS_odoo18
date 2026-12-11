from odoo import api, fields, models, _
import pytz


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    investment_registration_id = fields.Many2one( 'investment.registration', string="Investment Registration",)