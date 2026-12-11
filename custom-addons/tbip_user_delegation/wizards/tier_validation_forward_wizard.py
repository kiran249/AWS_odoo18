from odoo import models,fields,api,_
from datetime import datetime

class TierForwardWizard(models.TransientModel):
    _inherit = "tier.validation.forward.wizard"


      
    def add_forward(self):
        res = super().add_forward()    
        review = self.env['tier.review'].search(
            [
                ('model', '=', self.res_model),
                ('res_id', '=', self.res_id),
            ],
            order='id desc',
            limit=1
        )
    
        if review:
            review._delegate_return_reviews(review)
    
        return res


    
    