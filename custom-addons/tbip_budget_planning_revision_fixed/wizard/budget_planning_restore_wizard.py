from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BudgetPlanningRestoreWizard(models.TransientModel):
    _name = "budget.planning.restore.wizard"
    _description = "Restore Budget Planning Wizard"

    budget_planning_id = fields.Many2one(
        "budget.planning",
        string="Budget Planning",
        required=True,
        readonly=True,
    )
    conflicting_planning_ids = fields.Many2many(
        "budget.planning",
        string="Conflicting Budget Plannings",
        compute="_compute_conflicting_plannings",
    )
    has_conflict = fields.Boolean(
        compute="_compute_conflicting_plannings",
    )
    conflict_message = fields.Html(
        string="Conflict Info",
        compute="_compute_conflicting_plannings",
    )
    comment = fields.Text(
        string="Comment",
        help="Provide a reason for restoring this record.",
    )

    @api.depends("budget_planning_id")
    def _compute_conflicting_plannings(self):
        for wiz in self:
            planning = wiz.budget_planning_id
            conflicts = self.env["budget.planning"]
            msg = ""
            if planning and planning.fiscal_year_id:
                # Search for active records with same fiscal year and company
                candidates = self.env["budget.planning"].search([
                    ("id", "!=", planning.id),
                    ("fiscal_year_id", "=", planning.fiscal_year_id.id),
                    ("company_id", "=", planning.company_id.id),
                    ("active", "=", True),
                ])
                conflicts = candidates

                if conflicts:
                    planning_names = ", ".join(
                        "<b>%s</b> (%s)" % (
                            c.name,
                            c.fiscal_year_id.name if c.fiscal_year_id else "",
                        )
                        for c in conflicts
                    )
                    msg = _(
                        '<div class="alert alert-warning" role="alert">'
                        '<i class="fa fa-exclamation-triangle"></i> '
                        '<strong>Warning:</strong> There is already an active '
                        'budget planning for the same fiscal year: %s<br/><br/>'
                        'If you confirm, the conflicting record(s) will be '
                        '<strong>archived</strong> and the current record will '
                        'be restored.'
                        '</div>'
                    ) % planning_names

            wiz.conflicting_planning_ids = conflicts
            wiz.has_conflict = bool(conflicts)
            wiz.conflict_message = msg

    def action_confirm_restore(self):
        """Confirm: archive conflicting records and restore the current one."""
        self.ensure_one()
        planning = self.budget_planning_id

        if not planning:
            raise UserError(_("No budget planning record found."))

        if planning.active:
            raise UserError(_("This record is already active."))

        # Archive any conflicting active records
        if self.conflicting_planning_ids:
            for conflict in self.conflicting_planning_ids:
                conflict.write({"active": False})
                if hasattr(conflict, "message_post"):
                    conflict.message_post(
                        body=_(
                            "Archived due to restoration of budget planning: %s"
                        ) % planning.name,
                    )
                # Log in history.move for the archived conflict record
                if "move_history_ids" in conflict._fields:
                    conflict.env["history.move"].create({
                        "budget_planning_id": conflict.id,
                        "sequence": max(conflict.move_history_ids.mapped("sequence") or [0]) + 1,
                        "requested_by": self.env.user.id,
                        "description": "Archived due to restoration of %s" % planning.name,
                        "status": "approved",
                        "done_by": self.env.user.id,
                        "validation_date": fields.Datetime.now(),
                        "comment": self.comment or "",
                    })

        # Restore the current record
        planning.write({"active": True})

        if hasattr(planning, "message_post"):
            planning.message_post(
                body=_("Budget planning restored to active status."),
            )

        # Log in history.move for the restored record
        if "move_history_ids" in planning._fields:
            archived_names = ", ".join(
                self.conflicting_planning_ids.mapped("name")
            ) if self.conflicting_planning_ids else ""
            description = "Restored to active status"
            if archived_names:
                description += " (archived conflicting: %s)" % archived_names
            planning.env["history.move"].create({
                "budget_planning_id": planning.id,
                "sequence": max(planning.move_history_ids.mapped("sequence") or [0]) + 1,
                "requested_by": self.env.user.id,
                "description": description,
                "status": "approved",
                "done_by": self.env.user.id,
                "validation_date": fields.Datetime.now(),
                "comment": self.comment or "",
            })

        # Open the restored record in form view
        return {
            "type": "ir.actions.act_window",
            "res_model": "budget.planning",
            "res_id": planning.id,
            "view_mode": "form",
            "target": "current",
        }
