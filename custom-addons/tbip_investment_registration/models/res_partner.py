from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_psu_agency = fields.Boolean(
        string='PSU / Government Agency',
        default=False,
    )