from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BudgetPlanningRevisionWizard(models.TransientModel):
    _name = "budget.planning.revision.wizard"
    _description = "Budget Planning Revision Wizard"

    budget_planning_id = fields.Many2one(
        "budget.planning",
        string="Budget Planning",
        required=True,
        readonly=True,
    )
    comment = fields.Text(
        string="Comment",
        required=True,
        help="Provide a reason for creating this revision.",
    )

    def action_confirm_revision(self):
        """Confirm the revision: archive the record and create a new revision."""
        self.ensure_one()
        planning = self.budget_planning_id

        if not planning:
            raise UserError(_("No budget planning record found."))

        if planning.state != "approved":
            raise UserError(
                _("Only approved records can be archived and revised.")
            )

        if not planning.active:
            raise UserError(_("This record is already archived."))

        # Delegate to the main action which handles everything:
        # archive, copy, hierarchy, history logs, chatter, etc.
        return planning.action_archive_record(comment=self.comment)
