from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    mail_debrand_brand_name = fields.Char(
        string="Custom Branding Text",
        config_parameter="tbip_mail_debrand.brand_name",
        help="Text that will be shown instead of 'Powered by Odoo' in "
        "outgoing emails. Leave empty to just remove the Odoo branding "
        "without replacing it.",
    )
    mail_debrand_brand_url = fields.Char(
        string="Branding URL",
        config_parameter="tbip_mail_debrand.brand_url",
        help="The link the Custom Branding Text will point to. If left "
        "empty, the branding text is shown as plain text (not clickable).",
    )