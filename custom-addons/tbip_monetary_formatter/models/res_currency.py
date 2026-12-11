from odoo import fields, models


class ResCurrency(models.Model):
    _inherit = "res.currency"

    monetary_format = fields.Selection(
        [
            ("default", "Default"),
            ("k", "In K (Thousands)"),
            ("m", "In M (Millions)"),
            ("b", "In B (Billions)"),
        ],
        string="Monetary Display Format",
        default="default",
        help="Default display format for monetary fields using this currency.\n"
             "Default: Normal display (e.g. $ 300,000.00)\n"
             "In K: Thousands (e.g. $ 300.00K)\n"
             "In M: Millions (e.g. $ 0.30M)\n"
             "In B: Billions (e.g. $ 0.0003B)",
    )
