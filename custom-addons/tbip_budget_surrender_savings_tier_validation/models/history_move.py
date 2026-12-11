# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    budget_surrender_savings_id = fields.Many2one(
        'budget.surrender.savings', string="Budget Surrender Savings"
    )
