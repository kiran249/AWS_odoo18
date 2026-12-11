from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    purchase_requisition_id=fields.Many2one('purchase.requisition',string="Purchase Requisition")