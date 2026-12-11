# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    budget_revenue_shortfall_id = fields.Many2one(
        'budget.revenue.shortfall', string="Budget Revenue Shortfall"
    )
