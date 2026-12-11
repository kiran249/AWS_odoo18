from odoo import models, fields, api, _
from odoo.exceptions import UserError


class BudgetPlanning(models.Model):
    _inherit = "budget.planning"

    active = fields.Boolean(default=True)

    unrevisioned_name = fields.Char(string="Original Name")

    is_archived = fields.Boolean(
        string="Archived Badge",
        compute="_compute_is_archived",
        store=True,
    )

    revision_number = fields.Integer(default=0, tracking=True)

    current_revision_id = fields.Many2one(
        "budget.planning",
        string="Current Revision",
        readonly=True,
    )

    old_revision_ids = fields.One2many(
        "budget.planning",
        "current_revision_id",
        string="Old Revisions",
        context={"active_test": False},
    )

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

    @api.depends("active")
    def _compute_is_archived(self):
        for rec in self:
            rec.is_archived = not rec.active

    # ---- Fields that should be copied on revision ----

    def _get_revision_o2m_fields(self):
        """Return the list of One2many field names (besides planning_line_ids)
        that should be deep-copied into a new revision.

        Override / extend this in other modules if they add more O2M fields
        to budget.planning that need revision copying.
        """
        return ['macro_indicator_line_ids']

    def _get_revision_skip_o2m_fields(self):
        """O2M fields that must NOT be copied (revision-internal or
        handled separately)."""
        return {'old_revision_ids', 'move_history_ids', 'message_ids',
                'activity_ids', 'website_message_ids'}

    # ---- Core copy logic ----

    def _get_revision_copy_fields(self):
        """Build a vals dict that captures everything the default copy() misses.

        Handles:
        * planning_line_ids  – deep-copied with parent_line_id hierarchy
                               remapped and stored-computed amounts preserved
        * macro_indicator_line_ids – deep-copied
        * All stored, non-copy scalar fields on the planning header (stored
          computed monetary totals, etc.)
        """
        self.ensure_one()
        vals = {}

        # ------------------------------------------------------------------
        # 1) planning_line_ids – with parent hierarchy & computed amounts
        # ------------------------------------------------------------------
        if self.planning_line_ids:
            # Build an index of old IDs → position so we can remap
            # parent_line_id references after creation.
            old_lines = self.planning_line_ids
            old_id_to_index = {
                line.id: idx for idx, line in enumerate(old_lines)
            }

            line_data_list = []
            for line in old_lines:
                line_vals = line.copy_data()[0]

                # copy_data() skips computed fields (copy=False by default).
                # These stored-compute+inverse fields hold user-entered data
                # on leaf nodes, so we must preserve them explicitly.
                line_vals['amt_current'] = line.amt_current
                line_vals['amt_plus_1'] = line.amt_plus_1
                line_vals['amt_plus_2'] = line.amt_plus_2

                # Preserve other fields that copy_data might skip
                line_vals['accounts_control'] = line.accounts_control
                line_vals['level'] = line.level

                # Mark parent index for remapping (temporary key,
                # removed before ORM create).
                if (line.parent_line_id
                        and line.parent_line_id.id in old_id_to_index):
                    line_vals['_parent_index'] = old_id_to_index[
                        line.parent_line_id.id
                    ]
                else:
                    line_vals['parent_line_id'] = False

                line_data_list.append(line_vals)

            # Store under a private key; copy() will handle it specially.
            vals['_planning_line_data'] = line_data_list

        # ------------------------------------------------------------------
        # 2) Other One2many fields – straightforward deep copy
        # ------------------------------------------------------------------
        for o2m_name in self._get_revision_o2m_fields():
            o2m_records = self[o2m_name]
            if o2m_records:
                vals[o2m_name] = [
                    (0, 0, rec.copy_data()[0]) for rec in o2m_records
                ]

        # ------------------------------------------------------------------
        # 3) All stored, non-copy scalar fields (stored computed totals etc.)
        # ------------------------------------------------------------------
        skip_o2m = (
            self._get_revision_skip_o2m_fields()
            | {'planning_line_ids'}
            | set(self._get_revision_o2m_fields())
        )
        for field_name, field in self._fields.items():
            if field_name in skip_o2m:
                continue
            if (not field.copy
                    and field.store
                    and field.type not in ("one2many", "many2many")):
                value = self[field_name]
                if field.type == "many2one":
                    vals[field_name] = value.id if value else False
                else:
                    vals[field_name] = value

        vals["unrevisioned_name"] = self.unrevisioned_name or self.name

        return vals

    def copy(self, default=None):
        """Override copy to handle planning line hierarchy and computed fields."""
        self.ensure_one()
        default = dict(default or {})
        revision_vals = self._get_revision_copy_fields()

        # Extract planning line data that needs special two-pass creation
        planning_line_data = revision_vals.pop('_planning_line_data', None)

        # Merge everything else into default
        default.update(revision_vals)

        # Prevent Odoo's default copy from attempting to duplicate
        # planning_line_ids on its own – we handle it below.
        default.setdefault('planning_line_ids', [])

        new_record = super(BudgetPlanning, self).copy(default)

        # ------------------------------------------------------------------
        # Create planning lines with correct parent_line_id hierarchy
        # ------------------------------------------------------------------
        if planning_line_data:
            PlanningLine = self.env['budget.planning.line']
            created_lines = []  # [(new_record, parent_index), ...]

            # First pass: create all lines without parent_line_id
            for line_vals in planning_line_data:
                parent_index = line_vals.pop('_parent_index', None)
                line_vals['planning_id'] = new_record.id
                line_vals['parent_line_id'] = False
                new_line = PlanningLine.create(line_vals)
                created_lines.append((new_line, parent_index))

            # Second pass: set parent_line_id using position-based mapping
            lines_to_update = {}
            for new_line, parent_index in created_lines:
                if parent_index is not None and parent_index < len(created_lines):
                    parent_line = created_lines[parent_index][0]
                    lines_to_update[new_line] = parent_line.id

            if lines_to_update:
                for line, parent_id in lines_to_update.items():
                    line.write({'parent_line_id': parent_id})

        return new_record

    # ---- Archive + Create Revision ----

    def action_archive_record(self, comment=None):
        self.ensure_one()

        if self.state != "approved":
            raise UserError(_("Only approved records can be archived and revised."))

        if not self.active:
            raise UserError(_("This record is already archived."))

        # Step 1: Archive current record
        self.write({"active": False})

        # Step 2: Create new revision
        copy_vals = {
            "revision_number": self.revision_number + 1,
            "active": True,
            "state": "draft",
        }
        # For Resource Envelope only: skip cascade copy of polymorphic
        # auth.document.record rows (cascade does not carry res_model,
        # which causes a NOT NULL violation on auth_document_record).
        # The auth.document.mixin's create() will auto-populate fresh
        # empty document slots on the new revision instead.
        if (
            self.budget_category == "resource_envelope"
            and "document_record_ids" in self._fields
        ):
            copy_vals["document_record_ids"] = []
        new_revision = self.copy(copy_vals)
        base_name = self.unrevisioned_name or self.name
        new_revision.name = "%s-%02d" % (base_name, new_revision.revision_number)
        new_revision.write({"state": "draft"})

        # Remove any approval history that got copied to the new revision
        if "move_history_ids" in new_revision._fields:
            new_revision.sudo().move_history_ids.unlink()

        # Step 3: Link revisions
        self.write({"current_revision_id": new_revision.id})
        self.old_revision_ids.write({"current_revision_id": new_revision.id})

        # Step 4: Chatter
        if hasattr(self, "message_post"):
            self.message_post(
                body=_("Archived. New revision created: %s") % new_revision.name
            )
            new_revision.message_post(
                body=_("Created from: %s") % self.name
            )

        # Step 5: History log on OLD (archived) record
        if "move_history_ids" in self._fields:
            self.env["history.move"].create({
                "budget_planning_id": self.id,
                "sequence": max(self.move_history_ids.mapped("sequence") or [0]) + 1,
                "requested_by": self.env.user.id,
                "description": "Archived and revision %s created" % new_revision.name,
                "status": "approved",
                "done_by": self.env.user.id,
                "validation_date": fields.Datetime.now(),
                "comment": comment or "",
            })

        # Step 6: Single history log on NEW revision record
        if "move_history_ids" in self._fields:
            self.env["history.move"].create({
                "budget_planning_id": new_revision.id,
                "sequence": 1,
                "requested_by": self.env.user.id,
                "description": "Revision created from %s" % self.name,
                "status": "approved",
                "done_by": self.env.user.id,
                "validation_date": fields.Datetime.now(),
                "comment": comment or "",
            })

        # Step 7: Open new revision
        return {
            "type": "ir.actions.act_window",
            "res_model": "budget.planning",
            "res_id": new_revision.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_archive_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Create Revision"),
            "res_model": "budget.planning.archive.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_plan_id": self.id,
            },
        }

    # ---- View ALL revisions by unrevisioned_name ----

    def action_view_revisions(self):
        """Open list/form of ALL revisions sharing the same base name."""
        self.ensure_one()
        base_name = self.unrevisioned_name or self.name
        all_revisions = self.with_context(active_test=False).search([
            "|",
            ("unrevisioned_name", "=", base_name),
            ("name", "=", base_name),
            ("id", "!=", self.id),
        ])
        return {
            "type": "ir.actions.act_window",
            "name": _("All Revisions"),
            "res_model": "budget.planning",
            "view_mode": "list,form",
            "domain": [("id", "in", all_revisions.ids)],
            "context": {"active_test": False},
            "target": "current",
        }

    # ---- Restore button action ----

    def action_restore_budget_planning(self):
        """Open the restore wizard for an archived budget planning."""
        self.ensure_one()
        if self.active:
            raise UserError(
                _("This record is already active. Restore is only for archived records.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Restore Budget Planning"),
            "res_model": "budget.planning.restore.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_budget_planning_id": self.id,
            },
        }
