from odoo import api, fields, models, _


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    
    enforce_supplimentary_six_month = fields.Boolean(
        string="Enforce 6-month wait on Supplementary Budget",
        config_parameter='tbip_budget_control.enforce_supplimentary_six_month',
    )