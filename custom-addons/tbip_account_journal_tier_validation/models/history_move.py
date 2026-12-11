from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    account_journal_id=fields.Many2one('account.journal',string="Account Journal")

    