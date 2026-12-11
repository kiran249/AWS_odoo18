from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    budget_ceiling_tier2_id=fields.Many2one('budget.ceiling.tier2',string="Budget Ceiling Tier2")

