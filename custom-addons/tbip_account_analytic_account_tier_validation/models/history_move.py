# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    analytic_account_id = fields.Many2one(
        'account.analytic.account', string="Analytic Account"
    )
