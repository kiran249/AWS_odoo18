from odoo import api, models, fields,_

class TierDefinition(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append("monthly.consolidated.cash.plan")
        return res
    
    def _tier_exception_models(self):
        res = super()._tier_exception_models()
        return res | {'monthly.consolidated.cash.plan'}
    
    
    
    
    
