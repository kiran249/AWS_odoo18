from odoo import api, models ,fields,_



class ResPartner(models.Model):
    _inherit = "res.partner"
    
    
    
    tier_validation_locked = fields.Boolean(string="Tier Validation Locked",copy=False)
    
    