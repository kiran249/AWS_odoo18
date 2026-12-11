from odoo import models, fields, api
from datetime import datetime

class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'
    
   
    
    def _prepare_tier_review_vals(self, definition, sequence):
        vals = super()._prepare_tier_review_vals(definition, sequence)
        vals.setdefault('assigned_datetime', fields.Datetime.now())
        return vals
    
    

    def _validate_tier(self, tiers=False):
        result = super()._validate_tier(tiers)      
        tier_reviews = tiers or self.review_ids      
        pending_reviews = tier_reviews.filtered(lambda r: r.status == "pending")
        pending_reviews.filtered(
            lambda r: not r.assigned_datetime
        ).write({
            "assigned_datetime": fields.Datetime.now(),
        })

        return result
    
    # def _forward_tier(self, tiers=False):
    #     self.ensure_one()
    #     tier_reviews = tiers or self.review_ids
    #
    #     user_reviews = tier_reviews.filtered(
    #         lambda review: review.status != "approved"
    #         and (self.env.user in review.reviewer_ids)
    #     )
    #
    #     status = "escalated" if self.env.context.get("is_escalation") else "forwarded"
    #
    #     user_reviews.write(
    #         {
    #             "status": status,
    #             "done_by": self.env.user.id,
    #             "reviewed_date": fields.Datetime.now(),
    #         }
    #     )
    #
    #     for review in user_reviews:
    #         rec = self.env[review.model].browse(review.res_id)
    #         rec._notify_forwarded_reviews()
            
            
    
    def _validated_states(self):
        res = super()._validated_states()
        res.append("escalated")
        return res

    
    
