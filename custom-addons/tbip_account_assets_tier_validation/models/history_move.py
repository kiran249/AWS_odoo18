from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"

    asset_id = fields.Many2one("asset.asset", string="Asset")
from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = 'history.move'
    _description = 'Moves History'

    asset_id = fields.Many2one(
        'asset.asset', string='Fixed Asset',
    )
