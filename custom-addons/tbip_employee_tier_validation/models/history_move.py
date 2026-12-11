from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    employee_id=fields.Many2one('hr.employee',string="Employees")