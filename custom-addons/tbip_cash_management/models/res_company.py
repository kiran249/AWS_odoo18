from odoo import models, fields, api, _

class ResCompany(models.Model):
    _inherit = 'res.company'
    
    enable_cash_plan_control=fields.Boolean(string="Enable Cash Plan Control",help="To Restrict Cash Payments based on Cash Plan.")
   

    