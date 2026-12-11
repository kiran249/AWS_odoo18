from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ProcurementPlanRestoreWizard(models.TransientModel):
    _name = "procurement.plan.restore.wizard"
    _description = "Restore Procurement Plan Wizard"

    plan_id = fields.Many2one(
        "procurement.plan",
        string="Procurement Plan",
        required=True,
        readonly=True,
    )
    conflicting_plan_ids = fields.Many2many(
        "procurement.plan",
        string="Conflicting Procurement Plans",
        compute="_compute_conflicting_plans",
    )
    has_conflict = fields.Boolean(compute="_compute_conflicting_plans")
    conflict_message = fields.Html(
        string="Conflict Info", compute="_compute_conflicting_plans")
    comment = fields.Text(
        string="Comment",
        help="Provide a reason for restoring this record.",
    )

    @api.depends("plan_id")
    def _compute_conflicting_plans(self):
        for wiz in self:
            plan = wiz.plan_id
            conflicts = self.env["procurement.plan"]
            msg = ""
            if plan and plan.unrevisioned_name:
                # Active plan(s) of the same revision lineage (same base ref).
                conflicts = self.env["procurement.plan"].search([
                    ("id", "!=", plan.id),
                    ("unrevisioned_name", "=", plan.unrevisioned_name),
                    ("active", "=", True),
                ])
                if conflicts:
                    names = ", ".join("<b>%s</b>" % c.name for c in conflicts)
                    msg = _(
                        '<div class="alert alert-warning" role="alert">'
                        '<i class="fa fa-exclamation-triangle"></i> '
                        '<strong>Warning:</strong> There is already an active '
                        'procurement plan for the same reference: %s<br/><br/>'
                        'If you confirm, the conflicting record(s) will be '
                        '<strong>archived</strong> and the current record will '
                        'be restored.'
                        '</div>'
                    ) % names
            wiz.conflicting_plan_ids = conflicts
            wiz.has_conflict = bool(conflicts)
            wiz.conflict_message = msg

    def action_confirm_restore(self):
        """Archive conflicting active revisions and restore the current one."""
        self.ensure_one()
        plan = self.plan_id
        if not plan:
            raise UserError(_("No procurement plan record found."))
        if plan.active:
            raise UserError(_("This record is already active."))

        SubStatus = self.env["sub.status"]
        cancel_sub = SubStatus.search([
            ("status_type", "=", "cancel"),
            ("model_ids.model", "=", "procurement.plan"),
        ], limit=1)

        # Re-point the ENTIRE revision lineage (every other record sharing the
        # base reference, active or already archived) to the restored record, so
        # the revision history stays consistent no matter which revision is
        # restored. Any record still active is archived + Cancelled (it is
        # superseded); already-archived siblings just get re-pointed (and their
        # Cancel sub-status ensured).
        if plan.unrevisioned_name:
            lineage = self.env["procurement.plan"].with_context(
                active_test=False).search([
                    ("id", "!=", plan.id),
                    ("unrevisioned_name", "=", plan.unrevisioned_name),
                ])
        else:
            lineage = self.conflicting_plan_ids
        for other in lineage:
            vals = {"current_revision_id": plan.id}
            if other.active:
                vals.update({
                    "active": False,
                    "state": "cancel",
                    "sub_status_id": cancel_sub.id if cancel_sub
                    else other.sub_status_id.id,
                })
                if hasattr(other, "message_post"):
                    other.message_post(
                        body=_("Archived due to restoration of procurement "
                               "plan: %s") % plan.name)
            elif cancel_sub and (
                    not other.sub_status_id
                    or other.sub_status_id.status_type != "cancel"):
                vals["sub_status_id"] = cancel_sub.id
            other.write(vals)

        # Restore this record as the current revision, but it must go through
        # approval again - reset to Draft with an Edit sub-status. The Edit
        # sub-status reflects the budget context: "Before Budget Approval" while
        # the fiscal year's budget is not yet approved, "After Budget Approval"
        # once it is.
        budget_approved = bool(
            plan.fiscal_year and plan.fiscal_year.is_budget_approved)
        edit_sub = SubStatus.search([
            ("status_type", "=", "edit"),
            ("model_ids.model", "=", "procurement.plan"),
            ("before_budget_approval", "=", not budget_approved),
        ], limit=1)
        plan.write({
            "active": True,
            "current_revision_id": False,
            "state": "draft",
            "sub_status_id": edit_sub.id if edit_sub else False,
        })
        if hasattr(plan, "message_post"):
            body = _("Procurement plan restored to Draft - it must go through "
                     "approval again.")
            if self.comment:
                body += _("<br/><b>Reason:</b> %s") % self.comment
            plan.message_post(body=body)

        return {
            "type": "ir.actions.act_window",
            "res_model": "procurement.plan",
            "res_id": plan.id,
            "view_mode": "form",
            "target": "current",
        }
