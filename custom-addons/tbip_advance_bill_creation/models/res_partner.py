from odoo import fields, models, api, _


class ResPartner(models.Model):
    _inherit = 'res.partner'
    
    beneficiary_type_id = fields.Many2one("beneficiary.type",string="Benificiary Type")