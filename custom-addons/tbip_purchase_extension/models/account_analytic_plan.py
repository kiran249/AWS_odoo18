from odoo import api, models


class AccountAnalyticPlan(models.Model):
    _inherit = "account.analytic.plan"

    @api.model
    def get_relevant_plans(self, **kwargs):
        plans = super().get_relevant_plans(**kwargs)

        user = self.env.user

        allowed_orgs = user.allowed_segment1_ids

        if allowed_orgs:
            allowed_org_ids = self.env["account.analytic.account"].search([
                ("id", "child_of", allowed_orgs.ids),
            ]).ids
        else:
            allowed_org_ids = []

        for plan in plans:
            plan["allowed_account_ids"] = []

            if plan["column_name"] == "x_plan2_id":
                plan["allowed_account_ids"] = allowed_org_ids

        return plans