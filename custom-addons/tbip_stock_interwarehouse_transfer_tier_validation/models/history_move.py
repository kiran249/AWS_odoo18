from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    interwarehouse_transfer_id = fields.Many2one(
        "stock.interwarehouse.transfer",
        string="Inter-Warehouse Transfer",
        ondelete="cascade",
    )
