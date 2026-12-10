from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    credit_block_overdue = fields.Boolean(
        related="company_id.credit_block_overdue", readonly=False)
    credit_overdue_grace_days = fields.Integer(
        related="company_id.credit_overdue_grace_days", readonly=False)
    credit_include_open_orders = fields.Boolean(
        related="company_id.credit_include_open_orders", readonly=False)
    credit_warning_threshold = fields.Float(
        related="company_id.credit_warning_threshold", readonly=False)
