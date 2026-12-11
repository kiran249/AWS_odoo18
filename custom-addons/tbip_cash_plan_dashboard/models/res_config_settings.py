# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cash_plan_dashboard_journal_ids = fields.Many2many(
        related='company_id.cash_plan_dashboard_journal_ids', readonly=False)
