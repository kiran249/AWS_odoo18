from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    monetary_scaling = fields.Selection(
        [
            ("threshold", "Threshold-Based"),
            ("fixed", "Fixed Unit"),
        ],
        string="Monetary Scaling",
        default="fixed",
        config_parameter="tbip_monetary_formatter.monetary_scaling",
        help="Threshold-Based: abbreviate only when the value reaches the "
             "selected unit (e.g. 100 in K stays 100).\n"
             "Fixed Unit: always divide by the selected unit "
             "(e.g. 100 in K becomes 0.10).",
    )
