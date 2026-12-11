from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"
    
    
    salary_allowance_cash_plan_id=fields.Many2one('salary.allowance.cash.plan',string="Salary & Allowance Cash Plan")

    