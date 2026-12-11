from odoo import models, api

class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model
    def get_mandatory_field_config(self):
        params = self.env['ir.config_parameter'].sudo()
        return {
            "marker": params.get_param('tbip_ui_controls.required_field_marker'),
            "color": params.get_param('tbip_ui_controls.required_field_marker_color'),
        }
