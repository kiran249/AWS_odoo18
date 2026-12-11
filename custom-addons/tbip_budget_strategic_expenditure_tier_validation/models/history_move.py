# -*- coding: utf-8 -*-
from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"

    strategic_expenditure_ceiling_id = fields.Many2one(
        'strategic.expenditure.ceiling',
        string="Strategic Expenditure Ceiling",
        ondelete='cascade',
    )
