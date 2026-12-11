from odoo import models

class ValidationReturnWizard(models.TransientModel):
    _inherit = 'tier.validation.return.wizard'

    def _get_model_field_map(self):
        res = super()._get_model_field_map()
        res.update({
            'cash.limit.adjustment': 'cash_limit_adjustment_id',
        })
        print("========================================================", res)
        return res