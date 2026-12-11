# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"


    is_bank_transfer_journal = fields.Boolean(
        string='Bank Transfer',
        help='Allow this journal to be used for Bank Transfers.',
    )

    include_in_cash_position = fields.Boolean(
        string='Include in Cash Position',
        default=True,
        help='Show this bank journal on the Cash Position dashboard. Only bank '
             'journals with this box ticked are included. Ticked by default.',
    )
