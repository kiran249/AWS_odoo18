from odoo import fields, models,api,_
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Activate me back when modules are migrated

    # module_tbip_base_tier_validation_formula = fields.Boolean(string="Tier Formula")
    # module_tbip_base_tier_validation_forward = fields.Boolean("Tier Forward & Backward")
    # module_tbip_base_tier_validation_server_action = fields.Boolean("Tier Server Action")
    # module_tbip_base_tier_validation_report = fields.Boolean("Tier Reports")
    
    
    @api.constrains('enable_approval_workflow')
    def _check_pending_waiting_reviews(self):
        for rec in self:
            if rec.enable_approval_workflow is False:
                pending_reviews = self.env['tier.review'].search([
                    ('status', 'in', ['pending', 'waiting'])
                ])
                
                if pending_reviews:
                    raise ValidationError(
                        "You cannot disable Approval Workflow because there are "
                        "pending or waiting reviews!"
                    )     