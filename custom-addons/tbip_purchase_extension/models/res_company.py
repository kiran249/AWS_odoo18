from odoo import fields, models, api

class ResCompany(models.Model):
    _inherit = "res.company"

    threshold_limit = fields.Float(
        string="Encumbrance / Commitment Threshold",
        currency_field="currency_id",
    )
