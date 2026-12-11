from odoo import models,fields,api,_
from odoo.exceptions import UserError


class TierForwardWizard(models.TransientModel):
    _inherit = "tier.validation.forward.wizard"



    def _send_forward_bus_notification(self):
        bus = self.env['bus.bus']
        partner = self.env.user.partner_id

        
        active_model = self.env.context.get('active_model')
        active_ids = self.env.context.get('active_ids', [])

        if not active_model or not active_ids:
            return

        records = self.env[active_model].browse(active_ids)

        for rec in records:
            bus._sendone(
                partner,
                'record.updated',
                {
                    'model': rec._name,
                    'res_id': rec.id,
                    'type': 'add_forward',
                }
            )

    
    
    
    
    
    
    def add_forward(self):
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids", [])

        current_review = self.env["tier.review"].search([
            ("model", "=", active_model),
            ("res_id", "in", active_ids),
            ("reviewer_id", "=", self.env.user.id),
            ("status", "=", "pending"),
        ], limit=1)

        if not current_review:
            return super().add_forward()
        
        existing = self.env["tier.review"].search([
            ("model", "=", active_model),
            ("res_id", "in", active_ids),
            ("done_by", "=", self.env.user.id),
            ("status", "=", "forwarded"),
            ("definition_id", "=", current_review.definition_id.id),
        ], limit=1)

        if existing:
            raise UserError("This record was already forwarded in this tier!")
    
        # existing = self.env["tier.review"].search([
        #     ("model", "=", active_model),
        #     ("res_id", "in", active_ids),
        #     ("done_by", "=", self.env.user.id),  
        #     ("status", "=", "forwarded"),
        #     ], limit=1)
    
        # if existing:
        #     raise UserError(
        #         "This record was already forwarded!"
               
        #     )
    
        result = super().add_forward()
        self._send_forward_bus_notification()
        return result
        
    
    
    

        
        
