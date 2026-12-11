# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    budget_plan_type_id = fields.Many2one(
        'budget.plan.type', string="Budget Plan Type"
    )