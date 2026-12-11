# -*- coding: utf-8 -*-
from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    sale_id = fields.Many2one('sale.order', string="Sale Order")
