from odoo import models, fields

class ResPartner(models.Model):
    _inherit = 'res.partner'

    entity_reference_id = fields.Char(string="Lender/Granter ID")
    partnership_type = fields.Selection([
        ('LENDER', 'Lender'),
        ('GRANTER', 'Granter')
    ])
    is_lending_agencies = fields.Boolean(string="Lending Agencies",default=False,)