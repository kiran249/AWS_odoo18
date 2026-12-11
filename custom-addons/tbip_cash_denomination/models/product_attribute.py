from odoo import fields, models


class ProductAttribute(models.Model):
    _inherit = 'product.attribute'

    is_denomination = fields.Boolean(
        string='Is Denomination',
        help='Mark the attribute that represents cash denominations. '
             'The face value is then read from its values to compute totals.',
    )
