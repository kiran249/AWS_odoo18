from odoo import api, fields, models, _

class TierReview(models.Model):
    _inherit = "tier.review"
 
    def write(self, vals):
        if vals.get("status") == "approved":
            for review in self:
                # Maker-checker of the Monthly Cash Plan only.
                if review.model != "monthly.cash.plan" or not review.res_id:
                    continue
                record = self.env[review.model].browse(review.res_id).exists()
                if record:
                    record._maker_checker_check(review)
        return super().write(vals)
        