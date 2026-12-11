from odoo import fields, models


class ProductTemplateAttributeValue(models.Model):
    _inherit = 'product.template.attribute.value'

    denomination_value = fields.Float(
        string='Denomination Value',
        digits='Product Price',
        help='Face value of this denomination (e.g. 5000 for a 5000 LAK note). '
             'Used to compute cash totals from note counts.',
    )
