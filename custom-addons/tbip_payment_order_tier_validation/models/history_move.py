from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    payment_order_id = fields.Many2one(
        "payment.order",
        string="Payment Order",
    )