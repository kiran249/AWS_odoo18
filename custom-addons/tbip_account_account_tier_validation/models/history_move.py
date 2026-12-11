# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    account_account_id = fields.Many2one(
        'account.account', string="Account"
    )
