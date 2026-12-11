# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    approved_budget_id = fields.Many2one(
        'approved.budget', string="Approved Budget"
    )
