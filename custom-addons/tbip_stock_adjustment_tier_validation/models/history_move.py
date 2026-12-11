# -*- coding: utf-8 -*-
from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"

    stock_adjustment_id = fields.Many2one(
        "stock.adjustment.request", string="Stock Adjustment"
    )
