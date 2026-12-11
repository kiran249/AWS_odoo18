from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"


    budget_ceiling_tier1_id=fields.Many2one('budget.ceiling.tier1',string="Budget Ceiling Tier1")

