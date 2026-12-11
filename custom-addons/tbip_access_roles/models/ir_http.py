from odoo import models


class IrHttp(models.AbstractModel):
    """Inject role-restriction data into the session so the JS layer
    can read it synchronously without RPC calls on every view load."""

    _inherit = "ir.http"

    def session_info(self):
        res = super().session_info()
        user = self.env.user
        role_mgmt = user.access_role_id.role_management_id
        if not role_mgmt:
            res["access_role_restrictions"] = None
            return res
        res["access_role_restrictions"] = {
            "is_debug": role_mgmt.is_debug,
            "is_chatter": role_mgmt.is_chatter,
            "is_readonly": role_mgmt.is_readonly,
            "models": [
                {
                    "model": r.model_id.model,
                    "is_hide_export": r.is_hide_export,
                    "is_hide_archive": r.is_hide_archive,
                    "is_hide_create": r.is_hide_create,
                    "is_model_readonly": r.is_model_readonly,
                    "report_ids": r.hide_report_ids.ids,
                    "action_ids": r.hide_actions_ids.ids,
                }
                for r in role_mgmt.model_access_ids
            ],
        }
        return res
