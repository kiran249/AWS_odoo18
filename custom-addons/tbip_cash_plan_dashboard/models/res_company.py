# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # ── Treasury Cash Planning ────────────────────────────────────────────
    # Kept apart from the Cash Availability setting: the dashboard's opening
    # cash may cover a different set of accounts than a release draws on.
    cash_plan_dashboard_journal_ids = fields.Many2many(
        'account.journal', 'res_company_cash_plan_dashboard_journal_rel',
        'company_id', 'journal_id', string='Treasury Bank and Cash Accounts',
        domain="[('type', 'in', ('bank', 'cash'))]",
        help='Bank and cash journals whose balance, the day before the fiscal '
             'year starts, is the Opening Cash Balance on the Treasury Cash '
             'Planning page. Each counts for the organisation set on the '
             'journal (Segment 1).')
