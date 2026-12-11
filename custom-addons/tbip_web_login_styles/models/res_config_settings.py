from odoo import api, fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    orientation = fields.Selection([
        ('middle', 'Default'),
        ('left', 'Left'),
        ('right', 'Right')
    ], config_parameter="tbip_web_login_styles.orientation")

    background = fields.Selection([
        ('color', 'Color'),
        ('image', 'Image'),
        ('url', 'URL')
    ], config_parameter="tbip_web_login_styles.background")

    image = fields.Binary(
        string="Background Image",
        attachment=True
    )

    image_filename = fields.Char(string="Filename")

    url = fields.Char(config_parameter="tbip_web_login_styles.url")

    color = fields.Char(config_parameter="tbip_web_login_styles.color")

    page_title = fields.Char(
        string="Login Page Title",
        config_parameter="tbip_web_login_styles.page_title",
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()

        res.update({
            'image': params.get_param('tbip_web_login_styles.image'),
            'image_filename': params.get_param('tbip_web_login_styles.image_filename'),
        })

        return res

    def set_values(self):
        super().set_values()
        params = self.env['ir.config_parameter'].sudo()

        params.set_param(
            'tbip_web_login_styles.image',
            self.image or ''
        )

        params.set_param(
            'tbip_web_login_styles.image_filename',
            self.image_filename or ''
        )