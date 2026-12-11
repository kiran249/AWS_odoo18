from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_advance = fields.Boolean(string="Advance")
    is_retention = fields.Boolean(string="Retention")
    bill_tax = fields.Boolean(
        string="Bill Tax",
        help="Enable this option to allow the product to be used for vendor bill tax vouchers.",
    )