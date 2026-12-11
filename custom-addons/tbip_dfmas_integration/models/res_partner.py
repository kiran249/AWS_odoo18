from odoo import models, fields

class ResPartner(models.Model):
    _inherit = 'res.partner'

    entity_reference_id = fields.Char(string="Lender_Granter_ID")
