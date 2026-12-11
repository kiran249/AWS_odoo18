# -*- coding: utf-8 -*-
"""Recompute the derived type fields on migrated expenditure-ceiling rows."""

from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    records = env['strategic.expenditure.ceiling'].search([])
    if records:
        records._compute_type_flags()
        records.flush_recordset(
            ['ceiling_type_option', 'is_capital', 'is_recurrent', 'is_cme'])
