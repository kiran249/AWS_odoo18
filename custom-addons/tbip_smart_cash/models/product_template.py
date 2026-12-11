from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

   
    is_smart_cash = fields.Boolean(string="Smart Cash")