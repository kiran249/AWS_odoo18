from odoo import models


class AccountAnalyticPlan(models.Model):
    _inherit = "account.analytic.plan"

    def action_view_analytical_accounts(self):
        # Reuse whatever the base method already builds (domain, name, etc.)
        # and just make sure the Org Chart view is offered alongside it,
        # instead of redefining the whole action here.
        action = super().action_view_analytical_accounts()
        view_modes = [v for v in action.get("view_mode", "list,form").split(",") if v]
        if "org" not in view_modes:
            view_modes.append("org")
        action["view_mode"] = ",".join(view_modes)
        return action