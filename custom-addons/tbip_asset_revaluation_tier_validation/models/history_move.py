from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = 'history.move'
    _description = 'Moves History'

    revalue_id = fields.Many2one(
        'asset.revalue', string='Asset Revaluation',
    )
