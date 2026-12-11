from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BudgetPlanRestoreWizard(models.TransientModel):
    _name = "budget.plan.restore.wizard"
    _description = "Restore Budget Plan Wizard"

    budget_plan_id = fields.Many2one(
        "budget.plan",
        string="Budget Plan",
        required=True,
        readonly=True,
    )
    conflicting_plan_ids = fields.Many2many(
        "budget.plan",
        string="Conflicting Budget Plans",
        compute="_compute_conflicting_plans",
    )
    has_conflict = fields.Boolean(
        compute="_compute_conflicting_plans",
    )
    conflict_message = fields.Html(
        string="Conflict Info",
        compute="_compute_conflicting_plans",
    )
    comment = fields.Text(
        string="Comment",
        help="Provide a reason for restoring this record.",
    )

    @api.depends("budget_plan_id")
    def _compute_conflicting_plans(self):
        for wiz in self:
            plan = wiz.budget_plan_id
            conflicts = self.env["budget.plan"]
            msg = ""
            if plan and plan.from_fiscal_year_id and plan.to_fiscal_year:
                try:
                    from_year = plan.from_fiscal_year_id.date_from.year
                    to_year = int(plan.to_fiscal_year)
                except (ValueError, TypeError, AttributeError):
                    wiz.conflicting_plan_ids = conflicts
                    wiz.has_conflict = False
                    wiz.conflict_message = ""
                    continue

                # Search for active records with overlapping fiscal years
                # and same budget type / company
                candidates = self.env["budget.plan"].search([
                    ("id", "!=", plan.id),
                    ("budget_plan_type_id", "=", plan.budget_plan_type_id.id),
                    ("company_id", "=", plan.company_id.id),
                    ("active", "=", True),
                ])
                for other in candidates:
                    try:
                        other_from = other.from_fiscal_year_id.date_from.year
                        other_to = int(other.to_fiscal_year)
                    except (ValueError, TypeError, AttributeError):
                        continue
                    if from_year <= other_to and other_from <= to_year:
                        conflicts |= other

                if conflicts:
                    plan_names = ", ".join(
                        "<b>%s</b> (%s - %s)" % (
                            c.name,
                            c.from_fiscal_year_id.name,
                            c.to_fiscal_year,
                        )
                        for c in conflicts
                    )
                    msg = _(
                        '<div class="alert alert-warning" role="alert">'
                        '<i class="fa fa-exclamation-triangle"></i> '
                        '<strong>Warning:</strong> There is already an active '
                        'budget plan for the same fiscal year(s): %s<br/><br/>'
                        'If you confirm, the conflicting record(s) will be '
                        '<strong>archived</strong> and the current record will '
                        'be restored.'
                        '</div>'
                    ) % plan_names

            wiz.conflicting_plan_ids = conflicts
            wiz.has_conflict = bool(conflicts)
            wiz.conflict_message = msg

    def action_confirm_restore(self):
        """Confirm: archive conflicting records and restore the current one."""
        self.ensure_one()
        plan = self.budget_plan_id

        if not plan:
            raise UserError(_("No budget plan record found."))

        if plan.active:
            raise UserError(_("This record is already active."))

        # Archive any conflicting active records
        if self.conflicting_plan_ids:
            for conflict in self.conflicting_plan_ids:
                conflict.write({"active": False})
                if hasattr(conflict, "message_post"):
                    conflict.message_post(
                        body=_(
                            "Archived due to restoration of budget plan: %s"
                        ) % plan.name,
                    )
                # Log in history.move for the archived conflict record
                if "move_history_ids" in conflict._fields:
                    conflict.env["history.move"].create({
                        "budget_plan_id": conflict.id,
                        "sequence": max(conflict.move_history_ids.mapped("sequence") or [0]) + 1,
                        "requested_by": self.env.user.id,
                        "description": "Archived due to restoration of %s" % plan.name,
                        "status": "approved",
                        "done_by": self.env.user.id,
                        "validation_date": fields.Datetime.now(),
                        "comment": self.comment or "",
                    })

        # Restore the current record
        plan.write({"active": True})

        if hasattr(plan, "message_post"):
            plan.message_post(
                body=_("Budget plan restored to active status."),
            )

        # Log in history.move for the restored record
        if "move_history_ids" in plan._fields:
            archived_names = ", ".join(self.conflicting_plan_ids.mapped("name")) if self.conflicting_plan_ids else ""
            description = "Restored to active status"
            if archived_names:
                description += " (archived conflicting: %s)" % archived_names
            plan.env["history.move"].create({
                "budget_plan_id": plan.id,
                "sequence": max(plan.move_history_ids.mapped("sequence") or [0]) + 1,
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
            "res_model": "budget.plan",
            "res_id": plan.id,
            "view_mode": "form",
            "target": "current",
        }
