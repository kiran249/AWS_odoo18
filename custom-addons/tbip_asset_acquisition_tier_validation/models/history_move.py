from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = 'history.move'
    _description = 'Moves History'

    acquisition_request_id = fields.Many2one(
        'asset.acquisition.request', string='Asset Acquisition Request',
    )
