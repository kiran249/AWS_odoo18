from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    po_requisition_id=fields.Many2one('po.requisition',string="PO Requisition")