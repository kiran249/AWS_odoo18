
from odoo import api, models


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append("bank.reconciliation.review")
        return res

    def _tier_exception_models(self):
        """Bank reconciliation reviews carry no segment fields, so the segment
        (Organization, etc.) requirement is waived for this model. Adding the
        model here makes 'segment_required' compute to False, so the
        Organization field is no longer mandatory on the tier definition."""
        res = super()._tier_exception_models()
        res.add("bank.reconciliation.review")
        return res