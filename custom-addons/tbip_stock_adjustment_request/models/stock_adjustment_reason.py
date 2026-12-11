# -*- coding: utf-8 -*-
from odoo import models, fields


class StockAdjustmentReason(models.Model):
    _name = "stock.adjustment.reason"
    _description = "Stock Adjustment Reason"
    _order = "sequence, name"

    name = fields.Char(string="Reason", required=True, translate=True)
    code = fields.Char(string="Code")
    sequence = fields.Integer(default=10)
    is_wastage = fields.Boolean(
        string="Is Wastage",
        help="When enabled, adjustments using this reason are checked against "
        "the product's wastage limit and require a justification when the "
        "written-off quantity exceeds the allowed wastage.",
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("code_uniq", "unique(code)", "The reason code must be unique."),
    ]
