# -*- coding: utf-8 -*-
from odoo import models, fields


class ProductTemplate(models.Model):
    _inherit = "product.template"

    wastage_percent = fields.Float(
        string="Wastage Limit (%)",
        digits=(5, 2),
        help="Allowed wastage as a percentage of the on-hand quantity at the "
        "adjustment location. A wastage decrease larger than this percentage "
        "of on-hand stock requires a written justification. "
        "Example: 5 means 5 kg may be written off per 100 kg on hand.",
    )
