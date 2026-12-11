from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    monetisation_order_id = fields.Many2one(
        'sale.order', string="Monetisation Order"
    )
