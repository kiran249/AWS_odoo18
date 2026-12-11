from odoo import models


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append('asset.acquisition.request')
        return res
