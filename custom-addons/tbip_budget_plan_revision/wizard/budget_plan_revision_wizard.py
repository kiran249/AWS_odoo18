from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BudgetPlanRevisionWizard(models.TransientModel):
    _name = "budget.plan.revision.wizard"
    _description = "Create Revision Wizard"

    budget_plan_id = fields.Many2one(
        "budget.plan",
        string="Budget Plan",
        required=True,
        readonly=True,
    )
    comment = fields.Text(
        string="Comment",
        required=True,
        help="Provide a reason for creating this revision.",
    )

    def action_confirm_revision(self):
        """Confirm: archive the record and create a new revision."""
        self.ensure_one()
        plan = self.budget_plan_id

        if not plan:
            raise UserError(_("No budget plan record found."))

        if plan.state != "approved":
            raise UserError(
                _("You can only create a revision from an Approved budget plan.")
            )

        if not plan.active:
            raise UserError(_("This record is already archived."))

        # Create the revision (archives self, returns new record)
        new_revision = plan.copy_revision_with_context()

        # Reset the new revision to draft so it can go through approval again
        new_revision.sudo().write({"state": "draft"})

        # Remove any approval history that got copied to the new revision
        if "move_history_ids" in new_revision._fields:
            new_revision.sudo().move_history_ids.unlink()

        # Add history entries
        if "move_history_ids" in plan._fields:
            # Log on the OLD (archived) record
            plan.env["history.move"].create({
                "budget_plan_id": plan.id,
                "sequence": max(plan.move_history_ids.mapped("sequence") or [0]) + 1,
                "requested_by": plan.env.user.id,
                "description": "Archived and revision %s created" % new_revision.name,
                "status": "approved",
                "done_by": plan.env.user.id,
                "validation_date": fields.Datetime.now(),
                "comment": self.comment or "",
            })

            # Single log on the NEW revision record
            plan.env["history.move"].create({
                "budget_plan_id": new_revision.id,
                "sequence": 1,
                "requested_by": plan.env.user.id,
                "description": "Revision created from %s" % plan.name,
                "status": "approved",
                "done_by": plan.env.user.id,
                "validation_date": fields.Datetime.now(),
                "comment": self.comment or "",
            })

        # Chatter with user comment
        if hasattr(plan, "message_post"):
            plan.message_post(
                body=_(
                    "Archived. New revision created: %s<br/>"
                    "<b>Reason:</b> %s"
                )
                % (new_revision.name, self.comment),
            )
            new_revision.message_post(
                body=_(
                    "Created from: %s<br/>"
                    "<b>Reason:</b> %s"
                )
                % (plan.name, self.comment),
            )

        # Open the new revision in form view
        return {
            "type": "ir.actions.act_window",
            "res_model": "budget.plan",
            "res_id": new_revision.id,
            "view_mode": "form",
            "target": "current",
        }
