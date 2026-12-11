# -*- coding: utf-8 -*-
from odoo import api, models


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append("strategic.expenditure.ceiling")
        return res

    # def _tier_exception_models(self):
    #     res = super()._tier_exception_models()
    #     return res | {'strategic.expenditure.ceiling'}