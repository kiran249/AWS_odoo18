from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    salary_commitment_plan_id=fields.Many2one('salary.commitment.plan',string="Salary & Allowance Commitment")

    