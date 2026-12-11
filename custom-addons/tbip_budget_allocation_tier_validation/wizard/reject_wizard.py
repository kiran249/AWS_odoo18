# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class RejectWizard(models.TransientModel):
    _name = "budget.allocation.reject.wizard"
    _description = "Budget Allocation Reject Wizard"

    res_model = fields.Char()
    res_id = fields.Integer()
    review_ids = fields.Many2many(comodel_name="tier.review")
    reject_type = fields.Selection(
        [("reset", "Reset to Draft"), ("permanent", "Permanently Reject")],
        string="Reject Type",
        default="reset",
        required=True,
    )
    comment = fields.Char()

    def action_reject(self):
        self.ensure_one()
        rec = self.env[self.res_model].browse(self.res_id)
        if self.comment:
            self.review_ids.write({"comment": self.comment})
        rec.with_context(
            reject_permanent=self.reject_type == "permanent"
        )._rejected_tier(self.review_ids)
        rec._update_counter({"review_deleted": True})
