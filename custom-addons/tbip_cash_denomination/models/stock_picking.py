from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    cash_payment_id = fields.Many2one(
        'account.payment',
        string='Cash Payment',
        copy=False,
        index=True,
        help='The payment this cash denomination transfer was created from.',
    )
