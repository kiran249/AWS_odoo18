from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    allow_negative_stock = fields.Boolean(
        string='Allow Negative Stock',
        help='Allow negative stock levels for the stockable products '
             'attached to this category. The option does not apply to products '
             'attached to sub-categories of this category.',
    )


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    allow_negative_stock = fields.Boolean(
        string='Allow Negative Stock',
        help='If this option is not active on this product nor on its '
             'product category and this product is a stockable product, '
             'then validation of the related stock moves will be blocked if '
             'the stock level becomes negative with the stock move.',
    )
