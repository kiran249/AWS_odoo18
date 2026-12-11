from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    approved_budget_default_amount = fields.Selection(
        selection=[
            ('set_to_zero', 'Set to Zero'),
            ('equal_to_planned', 'Set Equal to Planned Amount'),
        ],
        string='Approved Budget Default Amount',
        default='equal_to_planned',
        config_parameter='tbip_budget_distribution.approved_budget_default_amount'
    )

    def set_values(self):
        super().set_values()
        # Trigger recompute on all approved.budget records
        budgets = self.env['approved.budget'].search([])
        budgets._compute_set_approved_to_zero()