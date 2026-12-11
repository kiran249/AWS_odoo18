from odoo import models,fields,api,_
from odoo.exceptions import ValidationError,UserError

class ResConfigSettings(models.TransientModel):
    _inherit="res.config.settings"
    
    
    enable_cash_plan_control=fields.Boolean(string="Enable Cash Plan Control",config_parameter='tbip_base.enable_cash_plan_control',
                                         related="company_id.enable_cash_plan_control",readonly=False)

            
            
    
    
    
    