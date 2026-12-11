from odoo import fields, models


class AssetClassification(models.Model):
    _name = 'asset.classification'
    _description = 'Asset Classification'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Selection(
        [
            ('tangible_fixed', 'Tangible'),
            ('intangible_fixed', 'Intangible'),
        ],
        string='Code',
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
    )
