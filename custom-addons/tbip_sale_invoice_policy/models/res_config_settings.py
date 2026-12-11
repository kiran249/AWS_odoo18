from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sale_default_invoice_policy = fields.Selection(
        related="company_id.sale_default_invoice_policy",
        readonly=False,
    )
