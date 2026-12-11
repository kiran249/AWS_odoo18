from odoo import fields, models, api, _
from odoo.exceptions import UserError


class ValidationReturnWizard(models.TransientModel):
    _inherit = "tier.validation.return.wizard"
   
        
        
        
    def _send_return_bus_notification(self):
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
                    'type': 'add_return',
                }
            )

    
    
    def add_return(self):
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids", [])
        
     
        existing = self.env["tier.review"].search([
            ("model", "=", active_model),
            ("res_id", "in", active_ids),
            ("done_by", "=", self.env.user.id),
            ("status", "=", "pending"),
            ("comment",'ilike',"returned")
        ], limit=1)
    
        if existing:
            raise UserError(
                "This record was already returned!"
            )
    
        result = super().add_return()
        self._send_return_bus_notification()
        return result

    
    
    
        
       
   