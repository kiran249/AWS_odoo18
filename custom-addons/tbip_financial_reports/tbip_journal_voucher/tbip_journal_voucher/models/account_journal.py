# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"
    
    
    allow_journal_entries = fields.Boolean(string="Allow Journal Entries")
    cheque_details = fields.Boolean(string="Cheque Details")
    payment_type = fields.Selection([
                    ('payment', 'Payment'),
                    ('receipt', 'Receipt'),
                    ('contra',  'Contra')
                    ], string='Payment Type')