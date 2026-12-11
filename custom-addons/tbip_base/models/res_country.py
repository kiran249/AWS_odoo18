from odoo import fields, models,api

class ResCountry(models.Model):
    _inherit = 'res.country'
    
    mobile_no_length = fields.Integer(string='Mobile No.Length')