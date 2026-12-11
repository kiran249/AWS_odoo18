

from odoo import api, models, fields


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"



    def restart_validation(self):
        res = super().restart_validation()

        for rec in self:
            if rec._name == "revenue.receipt":
                rec._create_revenue_receipt_history_entry_restart()

                vals = {}
                if rec.state != "draft":
                    vals["state"] = "draft"

                # Reset the TAXRIS/collection cycle so the button
                # reappears after re-approval
                if rec.taxris_status == "recorded":
                    vals["taxris_status"] = 'not_sent'   # or the initial value, e.g. 'pending'

                if vals:
                    rec.sudo().write(vals)

        return res