from odoo import models


class TierReview(models.Model):
    _inherit = "tier.review"

    def write(self, vals):
        # Maker-checker of the Monthly Consolidated Cash Plan only: covers
        # every route that approves a review (Validate, comment pop-up, batch
        # approval, Verify, auto-validation).
        if vals.get("status") == "approved":
            for review in self:
                if review.model != "monthly.consolidated.cash.plan" or not review.res_id:
                    continue
                record = self.env[review.model].browse(review.res_id).exists()
                if record:
                    record._maker_checker_check(review)
        return super().write(vals)
