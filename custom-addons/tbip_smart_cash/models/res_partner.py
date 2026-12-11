from odoo import fields, models, api, _


class ResPartner(models.Model):
    _inherit = 'res.partner'
    
   
    is_smart_cash = fields.Boolean(default=False,string="Smart Cash Creater")