from odoo import models

class ValidationReturnWizard(models.TransientModel):
    _inherit = 'tier.validation.return.wizard'

    def _get_model_field_map(self):
        res = super()._get_model_field_map()
        res.update({
            'consolidated.budget.allocation': 'consolidated_budget_allocation_id',
        })
        print("========================================================", res)
        return res