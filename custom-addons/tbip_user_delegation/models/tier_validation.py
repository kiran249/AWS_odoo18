from odoo import models, fields,api, _
from odoo.exceptions import UserError, ValidationError



class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'
    
    
    
    
    def request_validation(self):
        reviews = super().request_validation()
    
        if not reviews:
            return reviews
    
        sequences = reviews.mapped('sequence')
        if not sequences:
            return reviews
    
        min_sequence = min(sequences)
    
        pending_reviews = reviews.filtered(
            lambda r: r.sequence == min_sequence
        )
    
        if pending_reviews:
            pending_reviews._delegate_return_reviews(pending_reviews)
    
        return reviews

    
    
    
   
    def _validate_tier(self, reviews):
        res = super()._validate_tier(reviews)        
        for rec in self:
            next_review = rec.review_ids.filtered(lambda r: r.status == 'waiting').sorted('sequence')            
            if next_review:
                next_review[0]._delegate_return_reviews(next_review[0])
        
        return res

    
    
    
    
    
    
    
    
    