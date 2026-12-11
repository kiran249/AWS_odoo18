from odoo import models, fields


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_revenue_payer = fields.Boolean(
        string="Revenue Payer",
        help="Enable this if the partner can make Revenue Payments to the Government."
    )