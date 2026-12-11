from odoo import api, fields, models, _


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    enforce_revenue_shortfall_six_month = fields.Boolean(
        string="Enforce 6-month wait on Revenue Shortfall",
        config_parameter='tbip_budget_control.enforce_revenue_shortfall_six_month',
    )
