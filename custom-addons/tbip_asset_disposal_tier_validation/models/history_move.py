from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = 'history.move'
    _description = 'Moves History'

    dispose_id = fields.Many2one(
        'asset.dispose', string='Asset Disposal',
    )
