from odoo import fields, models

class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_public_deposit = fields.Boolean(string="Public Deposit",default=False)