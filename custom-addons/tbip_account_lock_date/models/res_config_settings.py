from odoo import fields, models,api,_


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    lock_grace_period_days = fields.Integer(related="company_id.lock_grace_period_days",readonly=False,)