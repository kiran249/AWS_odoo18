from odoo import models, fields, api, _


class BudgetPlanningArchiveWizard(models.TransientModel):
    _name = "budget.planning.archive.wizard"
    _description = "Create Revision Wizard"

    planning_id = fields.Many2one("budget.planning", required=True)
    comment = fields.Text(string="Comment")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_id = self.env.context.get("active_id")
        active_model = self.env.context.get("active_model")
        if active_model == "budget.planning" and active_id:
            res["planning_id"] = active_id
        return res

    def action_confirm(self):
        self.ensure_one()
        action = self.planning_id.action_archive_record(comment=self.comment)
        return action
