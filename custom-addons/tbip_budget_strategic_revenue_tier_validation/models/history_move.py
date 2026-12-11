# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    strategic_revenue_target_id = fields.Many2one(
        'strategic.revenue.targets', string="Strategic Revenue Target"
    )
