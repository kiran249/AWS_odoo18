from odoo import models

class ValidationReturnWizard(models.TransientModel):
    _inherit = 'tier.validation.return.wizard'

    def _get_model_field_map(self):
        res = super()._get_model_field_map()
        res.update({
            'cash.limit.release.plan': 'cash_limit_release_plan_id',
        })
        print("========================================================", res)
        return res