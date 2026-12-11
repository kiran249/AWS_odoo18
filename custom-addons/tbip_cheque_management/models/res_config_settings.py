# models/res_config_settings.py
# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    warning_cheque_limit = fields.Integer(
        related="company_id.warning_cheque_limit",
        string="Warning Cheque Limit",
        readonly=False,
    )
    cheque_stale_days = fields.Integer(
        related="company_id.cheque_stale_days",
        string="Stale Cheque After (days)",
        readonly=False,
    )

class ResCompany(models.Model):
    _inherit = "res.company"

    warning_cheque_limit = fields.Integer(string="Warning Cheque Limit")
    cheque_stale_days = fields.Integer(
        string="Stale Cheque After (days)",
        help="An issued cheque not cashed after this many days is flagged as "
             "stale in the Uncashed Cheque Report. 0 = no flag.",
    )