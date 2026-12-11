# -*- coding: utf-8 -*-
from odoo import models, fields


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    is_adjustment = fields.Boolean(
        string="Is Adjustment",
        help="Mark this operation type as a Stock Adjustment. Adjustment "
        "transfers are excluded from the standard Transfers menus and appear "
        "under the Adjustments menu. Stock is posted against a virtual "
        "inventory-adjustment location.",
    )
    adjustment_location_id = fields.Many2one(
        "stock.location",
        string="Adjustment Counterpart Location",
        domain="[('usage', '=', 'inventory')]",
        help="Virtual inventory-loss location used as the counterpart when "
        "posting adjustments for this operation type. Defaults to the "
        "standard Inventory Adjustment location.",
    )
