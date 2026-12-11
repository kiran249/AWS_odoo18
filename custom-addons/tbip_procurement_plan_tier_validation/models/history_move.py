from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    procurement_plan_id=fields.Many2one('procurement.plan',string="Procurement Plan")