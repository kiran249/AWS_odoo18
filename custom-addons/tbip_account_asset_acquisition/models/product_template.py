from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_fixed_asset = fields.Boolean(
        string='Fixed Asset',
        help='When enabled, each unit received of this product creates '
             'one asset.asset record on receipt validation, and the '
             'purchased line cost is distributed evenly across those '
             'assets. When disabled, a single asset record is created '
             'per receipt line and the full line cost is booked on '
             'that one record.',
    )
