from odoo import models, fields,api, _



class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'
    

    
    # def _send_request_validation_bus_notification(self, action):
    #     bus = self.env['bus.bus']
    #     partner = self.env.user.partner_id
    #
    #     for rec in self:
    #         bus._sendone(
    #             partner,
    #             'record.updated',
    #             {
    #                 'model': rec._name,
    #                 'res_id': rec.id,
    #                 'type': action,
    #             }
    #         )
    
    def _send_request_validation_bus_notification(self, action):
        bus = self.env['bus.bus']
    
        partners = (
            self.mapped('review_ids.reviewer_ids.partner_id')
            | self.env.user.partner_id
        )
    
        for rec in self:
            for partner in partners:
                bus._sendone(
                    partner,
                    'record.updated',
                    {
                        'model': rec._name,
                        'res_id': rec.id,
                        'type': action,
                    }
                )
                
    
    def _send_restart_validation_bus_notification(self, partners):
        bus = self.env['bus.bus']
    
        for rec in self:
            for partner in partners:
                bus._sendone(
                    partner,
                    'record.updated',
                    {
                        'model': rec._name,
                        'res_id': rec.id,
                        'type': 'restart_validation',
                    }
                )


    
    



    
    
    
    def request_validation(self):
        result = super().request_validation()
        self._send_request_validation_bus_notification('request_validation')
        return result
    
    
    # def restart_validation(self):
    #     result = super().restart_validation()
    #     self._send_request_validation_bus_notification('restart_validation')
    #     return result
    
    def restart_validation(self):
        old_partners = self.mapped('review_ids.reviewer_ids.partner_id')    
        result = super().restart_validation()
        partners = old_partners | self.env.user.partner_id    
        self._send_restart_validation_bus_notification(partners)    
        return result

    
    
    def _validate_tier(self, reviews):       
        result = super()._validate_tier(reviews)
        self._send_request_validation_bus_notification('_validate_tier')
        return result
    
    def _rejected_tier(self, reviews):
        result = super()._rejected_tier(reviews)
        self._send_request_validation_bus_notification('_rejected_tier')
        return result
    
    
    
        
        
    
    
         
    
    

    
    
    
    
    
    
    