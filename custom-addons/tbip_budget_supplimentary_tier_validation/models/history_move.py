# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    budget_supplimentary_id = fields.Many2one(
        'budget.supplimentary', string="Budget Supplimentary"
    )
