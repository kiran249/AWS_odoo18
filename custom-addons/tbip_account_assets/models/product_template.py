from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_asset = fields.Boolean(
        string='Is Asset',
        help='Mark this product as an asset. Products flagged as assets '
             'are listed under Asset Management > Products.',
    )
    asset_category_id = fields.Many2one(
        'asset.category',
        string='Asset Category',
        help='Links this product to an asset category.',
    )
