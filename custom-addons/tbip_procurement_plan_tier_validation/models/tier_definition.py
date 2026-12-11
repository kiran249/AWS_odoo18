from odoo import api, models, fields,_

class TierDefinition(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append("procurement.plan")
        return res
    
    
    
    
    
