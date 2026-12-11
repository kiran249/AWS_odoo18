# Copyright 2025 Techno Brain Group
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BudgetPlanRevisionMixin(models.Model):
    """First pass: inject base.revision fields onto budget.plan."""
    _name = "budget.plan"
    _inherit = ["budget.plan", "base.revision"]

    # Re-point the abstract mixin's relational fields to budget.plan
    current_revision_id = fields.Many2one(
        comodel_name="budget.plan",
        string="Current Revision",
        readonly=True,
        copy=True,
    )
    old_revision_ids = fields.One2many(
        comodel_name="budget.plan",
        inverse_name="current_revision_id",
        string="Old Revisions",
        readonly=True,
        domain=["|", ("active", "=", False), ("active", "=", True)],
        context={"active_test": False},
    )


class BudgetPlanRevision(models.Model):
    """Second pass: add revision copy logic and button action."""
    _inherit = "budget.plan"

    # Override revision_count to count ALL revisions sharing same base name
    revision_count = fields.Integer(
        compute="_compute_revision_count_all",
        string="Revision Count",
    )

    @api.depends("unrevisioned_name", "name")
    def _compute_revision_count_all(self):
        for rec in self:
            base_name = rec.unrevisioned_name or rec.name
            if base_name:
                count = self.with_context(active_test=False).search_count([
                    "|",
                    ("unrevisioned_name", "=", base_name),
                    ("name", "=", base_name),
                    ("id", "!=", rec.id),
                ])
                rec.revision_count = count
            else:
                rec.revision_count = 0

    # ---- Overrides for revision with matrix data ----

    def _get_new_rev_data(self, new_rev_number):
        """Override to use self.name as the base reference.
        budget.plan generates its name via sequence in create(),
        so unrevisioned_name may not have been set correctly
        on the original record."""
        self.ensure_one()
        # Use the current name as the base if unrevisioned_name is not set
        base_name = self.unrevisioned_name or self.name
        return {
            "revision_number": new_rev_number,
            "unrevisioned_name": base_name,
            "name": "%s-%02d" % (base_name, new_rev_number),
            "old_revision_ids": [(4, self.id, False)],
        }

    def _get_revision_copy_fields(self):
        """Return dict of field values that must be explicitly copied
        because they have copy=False on the original model."""
        self.ensure_one()
        vals = {}
        # Deep-copy matrix_data JSON
        if self.matrix_data:
            vals["matrix_data"] = json.loads(json.dumps(self.matrix_data))
        # Copy budget_content HTML
        if self.budget_content:
            vals["budget_content"] = self.budget_content
        return vals
    
    def _get_new_rev_data(self, new_rev_number):
        self.ensure_one()
        base_name = self.unrevisioned_name or self.name
        return {
            "revision_number": new_rev_number,
            "unrevisioned_name": base_name,
            "name": "%s-%02d" % (base_name, new_rev_number),
            "old_revision_ids": [(4, self.id, False)],
            "document_record_ids": [],   # ← ADD THIS
        }

    def copy_revision_with_context(self):
        self.ensure_one()

        default_data = self.default_get([])
        new_rev_number = self.revision_number + 1
        vals = self._get_new_rev_data(new_rev_number)
        default_data.update(vals)

        copy_fields = self._get_revision_copy_fields()
        default_data.update(copy_fields)

        # Step 1: Archive the original
        self.write({"active": False})

        # Step 2: Create the new revision (no documents carried over —
        # the mixin will auto-populate empty slots for active templates)
        default_data["active"] = True
        new_revision = self.copy(default_data)

        # Step 3: Link old revisions
        self.old_revision_ids.write({"current_revision_id": new_revision.id})
        self.write({"current_revision_id": new_revision.id})
        return new_revision

    def _prepare_revision_data(self, new_revision):
        """Archive the old record and link to the new revision."""
        return {
            "active": False,
            "current_revision_id": new_revision.id,
        }

    # ---- Smart button action ----

    def action_view_revisions(self):
        """Open list/form of ALL revisions sharing the same base name,
        including ones not directly linked via old_revision_ids.
        This ensures that even after restoring a middle revision,
        all other archived/active revisions remain visible."""
        self.ensure_one()
        base_name = self.unrevisioned_name or self.name
        # Find all records with the same unrevisioned_name (or name matching base)
        all_revisions = self.with_context(active_test=False).search([
            "|",
            ("unrevisioned_name", "=", base_name),
            ("name", "=", base_name),
            ("id", "!=", self.id),
        ])
        return {
            "type": "ir.actions.act_window",
            "name": _("All Revisions"),
            "res_model": "budget.plan",
            "view_mode": "list,form",
            "domain": [("id", "in", all_revisions.ids)],
            "context": {"active_test": False},
            "target": "current",
        }

    # ---- Button action — opens revision wizard ----

    def action_create_revision(self):
        """Open the revision wizard with confirmation and comment."""
        self.ensure_one()
        if self.state != "approved":
            raise UserError(
                _("You can only create a revision from an Approved budget plan.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Create Revision"),
            "res_model": "budget.plan.revision.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_budget_plan_id": self.id,
            },
        }

    # ---- Restore button action — opens restore wizard ----

    def action_restore_budget_plan(self):
        """Open the restore wizard for an archived budget plan."""
        self.ensure_one()
        if self.active:
            raise UserError(
                _("This record is already active. Restore is only for archived records.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Restore Budget Plan"),
            "res_model": "budget.plan.restore.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_budget_plan_id": self.id,
            },
        }
