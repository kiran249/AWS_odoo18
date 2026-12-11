from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_depositor = fields.Boolean(
        string="Depositor",
        help="Enable this partner to be selected as a Public Depositor.",
    )