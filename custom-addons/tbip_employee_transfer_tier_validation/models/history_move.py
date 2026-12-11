from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    employee_transfer_id = fields.Many2one('employee.transfer',string="Employees")