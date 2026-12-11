from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

# Marker used to recognise the auto-generated views/actions for a config.
AUTO_TAG = "tbip_revision_auto"

# ORM-managed fields that must never be carried over during a copy.
MAGIC_FIELDS = {
    "id", "create_uid", "create_date", "write_uid", "write_date",
    "display_name", "__last_update",
}


class RevisionConfigLine(models.Model):
    """One One2many field on the target model that must be deep-copied
    into a new revision.

    * If ``parent_field`` is set, the lines form a self-referential
      hierarchy and the parent links are re-mapped onto the copies.
    * ``preserve_fields`` is a comma separated list of field names that
      must be carried over explicitly (typically stored-computed fields
      with ``copy=False`` that actually hold user data).
    """

    _name = "revision.config.line"
    _description = "Revision - Line Field To Copy"

    config_id = fields.Many2one(
        "revision.config", required=True, ondelete="cascade"
    )
    field_id = fields.Many2one(
        "ir.model.fields",
        string="One2many Field",
        required=True,
        ondelete="cascade",
        domain="[('model_id', '=', parent_model_id), ('ttype', '=', 'one2many')]",
    )
    field_name = fields.Char(related="field_id.name", store=True, string="Field")
    parent_model_id = fields.Many2one(
        related="config_id.model_id", string="Parent Model"
    )
    parent_field = fields.Char(
        string="Hierarchy Parent Field",
        help="Self-referential Many2one on the line (e.g. parent_line_id). "
             "Leave empty if the lines are not hierarchical.",
    )
    preserve_fields = fields.Char(
        string="Preserve Fields",
        help="Comma separated field names on the line that must be copied "
             "explicitly (e.g. stored computed amounts: amt_current,amt_plus_1).",
    )


class RevisionConfig(models.Model):
    """One record per model on which the revision feature is enabled.

    Enabling a config (button *Apply*) provisions everything needed on the
    target model with no per-model code:
        * manual revision fields (x_revision_number, x_current_revision_id,
          x_old_revision_ids, x_unrevisioned_name, x_revision_count and,
          when missing, x_active);
        * a form-view inheritance adding the Create Revision / Restore
          buttons, the Archived ribbon and the Revisions smart button;
        * a search-view inheritance adding Active/Archived/All filters;
        * a server action backing the smart button.
    """

    _name = "revision.config"
    _description = "Revision Configuration"

    name = fields.Char(required=True)
    model_id = fields.Many2one(
        "ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
    )
    model_name = fields.Char(related="model_id.model", store=True, string="Technical Model")
    enabled = fields.Boolean(string="Enabled", default=False, copy=False)

    name_field = fields.Char(
        string="Reference Field",
        default="name",
        required=True,
        help="Char field used as the document reference (used for naming "
             "revisions and grouping them).",
    )

    domain = fields.Char(
        string="Eligibility Domain",
        default="[]",
        help="Optional domain. Only records matching it can be revised. "
             "Leave as [] to allow all records.",
    )

    # --- Approval gate --------------------------------------------------
    require_state = fields.Boolean(
        string="Require State Before Revision",
        help="If set, a record can only be revised when its state field "
             "equals the given value (e.g. state == 'approved').", default=True
    )
    state_field = fields.Char(string="State Field", default="state")
    state_value = fields.Char(string="Required State Value", default="approved")
    draft_state_value = fields.Char(
        string="New Revision State",
        default="draft",
        help="Value written to the state field on the freshly created "
             "revision. Used only as a fallback when no Restart Method is set.",
    )
    restart_method = fields.Char(
        string="Restart Approval Method",
        help="Method called on the new revision to reset its approval "
             "workflow (e.g. restart_validation). If empty, the New Revision "
             "State value is written directly instead.",
    )

    # --- Lines to deep-copy --------------------------------------------
    line_ids = fields.One2many(
        "revision.config.line", "config_id", string="Line Fields To Copy"
    )

    # --- Restore conflict detection ------------------------------------
    conflict_field_ids = fields.Many2many(
        "ir.model.fields",
        string="Conflict Fields",
        domain="[('model_id', '=', model_id), ('store', '=', True)]",
        help="On restore, other ACTIVE records sharing the same value for "
             "ALL of these fields are treated as conflicting and archived "
             "(e.g. fiscal_year_id, company_id).",
    )

    # # --- Optional history log ------------------------------------------
    # history_model_id = fields.Many2one(
    #     "ir.model",
    #     string="History Model",
    #     help="Optional audit model to log revision/restore events "
    #          "(e.g. history.move). Leave empty to log to chatter only.",
    # )
    # history_relation_field = fields.Char(
    #     string="History Relation Field",
    #     help="Many2one field on the history model pointing to the record "
    #          "(e.g. budget_planning_id).",
    # )
    # history_description_field = fields.Char(
    #     string="History Description Field", default="description"
    # )
    # history_comment_field = fields.Char(string="History Comment Field")
    # history_sequence_field = fields.Char(string="History Sequence Field")
    # history_user_fields = fields.Char(
    #     string="History User Fields",
    #     help="Comma separated user Many2one fields set to the current user "
    #          "(e.g. requested_by,done_by).",
    # )
    # history_date_field = fields.Char(string="History Date Field")
    # history_status_field = fields.Char(string="History Status Field")
    # history_status_value = fields.Char(string="History Status Value")

    # --- Bookkeeping of generated records ------------------------------
    form_view_id = fields.Many2one("ir.ui.view", copy=False)
    search_view_id = fields.Many2one("ir.ui.view", copy=False)
    server_action_id = fields.Many2one("ir.actions.server", copy=False)

    allowed_group_ids = fields.Many2many(
        "res.groups",
        "revision_config_res_groups_rel",
        "config_id",
        "group_id",
        string="Allowed Groups",
        help="If set, only users belonging to ANY of these groups will see "
             "the Create Revision / Restore buttons and the Revisions smart "
             "button. Leave empty to allow all users.",
    )

    _sql_constraints = [
        ("model_uniq", "unique(model_id)", "A revision configuration already exists for this model."),
    ]

    def _ensure_group_xml_id(self, group):
        """Return an XML ID usable in <button groups='...'>.
        If the group has no external id (e.g. created from the UI),
        auto-register one under the tbip_revision module so the
        generated view arch resolves cleanly."""
        self.ensure_one()
        xid = group.sudo().get_external_id().get(group.id)
        if xid:
            return xid
        safe_name = "".join(
            c if c.isalnum() or c == "_" else "_"
            for c in (group.name or "group_%d" % group.id).lower()
        )
        xml_name = "auto_group_%d_%s" % (group.id, safe_name)
        Data = self.env["ir.model.data"].sudo()
        existing = Data.search([
            ("module", "=", "tbip_revision"),
            ("name", "=", xml_name),
        ], limit=1)
        if not existing:
            Data.create({
                "name": xml_name,
                "module": "tbip_revision",
                "model": "res.groups",
                "res_id": group.id,
                "noupdate": True,
            })
        return "tbip_revision.%s" % xml_name

    # ==================================================================
    #  Helpers
    # ==================================================================
    def _active_field(self):
        """Return the archive field name on the target model: the native
        ``active`` if present, otherwise the manual ``x_active``."""
        self.ensure_one()
        Model = self.env[self.model_name]
        return "active" if "active" in Model._fields else "x_active"

    def _get_for_model(self, model_name):
        return self.search(
            [("model_name", "=", model_name), ("enabled", "=", True)], limit=1
        )

    @api.onchange("model_id")
    def _onchange_model_id(self):
        for cfg in self:
            if cfg.model_id and not cfg.name:
                cfg.name = cfg.model_id.name

    # ==================================================================
    #  Provisioning: manual fields
    # ==================================================================
    def _ensure_field(self, name, ttype, label, **extra):
        """Create a manual field on the target model if it does not exist."""
        self.ensure_one()
        IrField = self.env["ir.model.fields"].sudo()
        existing = IrField.search(
            [("model", "=", self.model_name), ("name", "=", name)], limit=1
        )
        if existing:
            return existing
        vals = {
            "name": name,
            "model_id": self.model_id.id,
            "model": self.model_name,
            "field_description": label,
            "ttype": ttype,
            "state": "manual",
            "store": True,
            "copied": False,
        }
        vals.update(extra)
        return IrField.create(vals)

    def _provision_fields(self):
        """Create all revision fields on the target model (idempotent)."""
        self.ensure_one()
        Model = self.env[self.model_name]

        self.env.registry.clear_cache()
        Model = self.env[self.model_name]

        # Archive field: create x_active only when no native active exists.
        if "active" not in Model._fields:
            self._ensure_field("x_active", "boolean", "Active", copied=True)

            # Manual boolean fields default to False, which would hide every
            # new record. Set existing rows active and register a True default
            # for new records.
            self.env.cr.execute(
                'UPDATE "%s" SET x_active = TRUE WHERE x_active IS NULL'
                % Model._table
            )
            self.env["ir.default"].set(self.model_name, "x_active", True)

        self._ensure_field("x_revision_number", "integer", "Revision")
        self._ensure_field(
            "x_unrevisioned_name", "char", "Original Reference"
        )
        self._ensure_field("x_revision_count", "integer", "Revision Count")
        # Many2one must exist before the One2many that inverses it.
        self._ensure_field(
            "x_current_revision_id",
            "many2one",
            "Current Revision",
            relation=self.model_name,
            on_delete="set null",
        )
        self._ensure_field(
            "x_old_revision_ids",
            "one2many",
            "Old Revisions",
            relation=self.model_name,
            relation_field="x_current_revision_id",
        )

    # ==================================================================
    #  Provisioning: server action + views
    # ==================================================================
    # def _provision_server_action(self):
    #     self.ensure_one()
    #     # Delegate to the Python method on revision.config — easier to
    #     # debug than embedded code, and keeps the family-walk logic in
    #     # one place (shared with create_revision / restore / _refresh_counts).
    #     code = (
    #         "config = env['revision.config'].sudo().search("
    #         "[('model_name', '=', '%(model)s'), ('enabled', '=', True)], limit=1)\n"
    #         "action = config._action_view_revisions(record) if config else False\n"
    #     ) % {"model": self.model_name}
    #
    #     vals = {
    #         "name": "%s: View Revisions" % self.name,
    #         "model_id": self.model_id.id,
    #         "state": "code",
    #         "code": code,
    #     }
    #     if self.server_action_id:
    #         self.server_action_id.sudo().write(vals)
    #     else:
    #         self.server_action_id = self.env["ir.actions.server"].sudo().create(vals)
    #     return self.server_action_id

    def _provision_server_action(self):
        self.ensure_one()
        code = (
                   "config = env['revision.config'].sudo().search("
                   "[('model_name', '=', '%(model)s'), ('enabled', '=', True)], limit=1)\n"
                   "# Re-browse the record with active_test=False so archived\n"
                   "# triggering-records (e.g. the previous revision) resolve cleanly.\n"
                   "active_id = env.context.get('active_id') or (record.id if record else False)\n"
                   "target = env['%(model)s'].with_context(active_test=False).browse(active_id) if active_id else env['%(model)s']\n"
                   "action = config._action_view_revisions(target) if config and target else False\n"
               ) % {"model": self.model_name}

        vals = {
            "name": "%s: View Revisions" % self.name,
            "model_id": self.model_id.id,
            "state": "code",
            "code": code,
        }

        # .exists() guards against the FK pointing at a deleted server action.
        # Without it, a stale FK silently no-ops the write below, the view arch
        # then bakes in a dead action ID, and the next Apply fails validation
        # with "Action N does not exist".
        existing = self.server_action_id.exists()
        if existing:
            existing.sudo().write(vals)
        else:
            self.server_action_id = self.env["ir.actions.server"].sudo().create(vals)

        # Tag the server action under tbip_revision so it gets cleaned up on
        # module uninstall (mirrors what we already do for the form view), and
        # so a later upgrade can find it deterministically.
        self._ensure_xml_id(self.server_action_id, "server_action")
        return self.server_action_id

    def _find_primary_view(self, view_type):
        return self.env["ir.ui.view"].search(
            [
                ("model", "=", self.model_name),
                ("type", "=", view_type),
                ("mode", "=", "primary"),
            ],
            order="priority,id",
            limit=1,
        )

    def _form_has_button_box(self):
        """True if the PRIMARY form view already ships a button box.
        We inspect the primary view's own arch_db — NOT the composed arch
        from get_view() — because the composition includes our own
        auto-view. Using get_view() would let our previous output decide
        our next output and flip the branch between saves, which caused
        upgrade-time ParseError on models whose primary has no button_box."""
        self.ensure_one()
        try:
            form = self._find_primary_view("form")
            if not form:
                return False
            arch = form.arch_db
            if isinstance(arch, bytes):
                arch = arch.decode("utf-8")
            from lxml import etree
            tree = etree.fromstring(arch)
            return bool(tree.xpath(
                "//div[@name='button_box'] | "
                "//div[contains(concat(' ', normalize-space(@class), ' '), ' oe_button_box ')]"
            ))
        except Exception:
            return False

    def _build_form_arch(self):
        self.ensure_one()
        af = self._active_field()
        create_action = self.env.ref(
            "tbip_revision.action_revision_create_wizard"
        ).id
        restore_action = self.env.ref(
            "tbip_revision.action_revision_restore_wizard"
        ).id
        server_action = self.server_action_id.id

        create_invisible = "not %s" % af
        state_field_node = ""
        if self.require_state:
            create_invisible += " or %s != '%s'" % (
                self.state_field,
                self.state_value,
            )
            # Only inject the state field if it isn't already present in the
            # resolved form arch. Some target models (e.g. tier-validated ones)
            # already render <field name="state"/> as a statusbar, and adding a
            # second copy causes OCA tier_validation to find TWO matches for its
            # button-injection xpath (_tier_validation_buttons_xpath) and inject
            # the Request Approval / Restart / Validate / Reject buttons twice.
            form = self._find_primary_view("form")
            form_arch = form.arch_db if form else ""
            needle_unquoted = 'name=' + chr(34) + self.state_field + chr(34)
            needle_quoted = "name='" + self.state_field + "'"
            if needle_unquoted not in form_arch and needle_quoted not in form_arch:
                state_field_node = (
                        '<field name="%s" invisible="1"/>' % self.state_field
                )

        # Opt-out per window action: setting context={'disable_revision': True}
        # on an ir.actions.act_window hides the revision buttons & smart button
        # even when state/active conditions would otherwise show them.
        create_invisible += " or context.get('disable_revision')"
        restore_invisible = "%s or context.get('disable_revision')" % af

        # External gates (fields owned by other modules, e.g. a
        # ``revision_allowed`` boolean from a workflow module) must NOT be
        # baked into the arch here. Persisting such references inside a view
        # tagged to tbip_revision creates a hidden cross-module coupling that
        # Odoo's loader cannot see, and view validation fails on any upgrade
        # that reloads the target model's views before the field-provider
        # module's Python has run. Extension modules ship their own inherit
        # view targeting the auto-generated form (via inherit_id on the
        # revision.config's form_view_id) and add their gate nodes there.
        # The Create Revision button carries class ``o_tbip_revision_create``
        # so extensions can xpath onto it via hasclass() reliably.

        # Resolve each selected group to an XML ID, registering one on the fly
        # for any group that doesn't already have one. Empty M2M -> no
        # groups= attribute, so buttons stay visible to every user.
        if self.allowed_group_ids:
            xml_ids = [self._ensure_group_xml_id(g) for g in self.allowed_group_ids]
            groups_attr = ' groups="%s"' % ",".join(xml_ids)
        else:
            groups_attr = ""

        smart_button = (
                           '<field name="x_revision_count" invisible="1"/>'
                           '<button name="%(srv)s" type="action" class="oe_stat_button o_tbip_revision_smart" '
                           'icon="fa-history" '
                           'invisible="x_revision_count == 0 or context.get(\'disable_revision\')"'
                           '%(grp)s>'
                           '<field name="x_revision_count" widget="statinfo" string="%(lbl)s"/>'
                           "</button>"
                       ) % {
                           "srv": server_action,
                           "grp": groups_attr,
                           "lbl": _("Revisions"),
                       }

        if self._form_has_button_box():
            button_box_block = (
                                   '<xpath expr="//div[@name=\'button_box\' or contains(concat(\' \', normalize-space(@class), \' \'), \' oe_button_box \')]" position="inside">'
                                   "%s</xpath>"
                               ) % smart_button
        else:
            button_box_block = (
                                   '<xpath expr="//sheet/*[1]" position="before">'
                                   '<div class="oe_button_box" name="button_box">%s</div>'
                                   "</xpath>"
                               ) % smart_button

        arch = (
                   "<data>"
                   '<xpath expr="//header" position="inside">'
                   '<field name="%(af)s" invisible="1"/>'
                   "%(state)s"
                   '<button name="%(restore)s" type="action" string="%(rlbl)s" '
                   'class="btn-warning" icon="fa-undo" invisible="%(rinv)s"%(grp)s/>'
                   "</xpath>"
                   '<xpath expr="//sheet/*[1]" position="before">'
                   '<widget name="web_ribbon" title="%(albl)s" '
                   'bg_color="text-bg-danger" invisible="%(af)s"/>'
                   "</xpath>"
                   "%(bbox)s"
                   "</data>"
               ) % {
                   "af": af,
                   "state": state_field_node,
                   "create": create_action,
                   "restore": restore_action,
                   "cinv": create_invisible,
                   "rinv": restore_invisible,
                   "grp": groups_attr,
                   "bbox": button_box_block,
                   "rlbl": _("Restore"),
                   "albl": _("Archived"),
               }
        return arch

    def _build_search_arch(self):
        self.ensure_one()
        af = self._active_field()
        return (
            '<xpath expr="//search" position="inside">'
            '<filter string="Active" name="rev_active" domain="[(\'%(af)s\',\'=\',True)]"/>'
            '<filter string="Archived" name="rev_archived" '
            'domain="[(\'%(af)s\',\'=\',False)]" context="{\'active_test\': False}"/>'
            '<filter string="All Revisions" name="rev_all" domain="[]" '
            "context=\"{'active_test': False}\"/>"
            "</xpath>"
        ) % {"af": af}

    def _ensure_xml_id(self, record, suffix):
        """Register ``record`` under the tbip_revision module via ir.model.data.

        This makes runtime-generated views and server-actions participate in
        Odoo's standard module-uninstall flow.  When tbip_revision is removed,
        Odoo walks every ir.model.data with ``module='tbip_revision'`` and
        deletes the referenced records — so without this tagging, our
        provisioned views and actions become orphans that survive uninstall
        and keep mutating target-model forms (e.g. doubling tier-validation
        button bindings because two <field name='state'/> are still injected).
        """
        self.ensure_one()
        if not record:
            return
        safe_model = self.model_name.replace('.', '_').replace('-', '_')
        xml_name = "auto_%s_%s" % (safe_model, suffix)
        Data = self.env['ir.model.data'].sudo()
        existing = Data.search([
            ('module', '=', 'tbip_revision'),
            ('name', '=', xml_name),
        ], limit=1)
        vals = {
            'model': record._name,
            'res_id': record.id,
        }
        if existing:
            if existing.res_id != record.id or existing.model != record._name:
                existing.write(vals)
        else:
            Data.create({
                'name': xml_name,
                'module': 'tbip_revision',
                'noupdate': True,  # don't try to update from data files
                **vals,
            })

    def _provision_views(self):
        self.ensure_one()
        View = self.env["ir.ui.view"].sudo()
        form = self._find_primary_view("form")
        if not form:
            raise UserError(
                _("No primary form view found for model '%s'. A form view is "
                  "required to add the revision buttons.") % self.model_name
            )

        # Deactivate any stale auto-view on this model that isn't our current
        # form_view_id. Guards against orphans left over from a previous config
        # that was lost without going through unlink() (uninstall+reinstall
        # cycles, manual deletes, half-rolled-back transactions). Without this
        # the orphan keeps composing into the target form with stale action
        # IDs and view validation fails before our fresh write lands.
        auto_form_name = "%s.%s.form" % (AUTO_TAG, self.model_name)
        stale_forms = View.search([
            ("name", "=", auto_form_name),
            ("model", "=", self.model_name),
            ("id", "!=", self.form_view_id.id or 0),
            ("active", "=", True),
        ])
        if stale_forms:
            stale_forms.write({"active": False})

        form_vals = {
            "name": auto_form_name,
            "model": self.model_name,
            "inherit_id": form.id,
            "mode": "extension",
            "arch": self._build_form_arch(),
            "active": True,
        }
        if self.form_view_id:
            self.form_view_id.write(form_vals)
        else:
            self.form_view_id = View.create(form_vals)

        search = self._find_primary_view("search")
        if search:
            # Same orphan-cleanup for the search side.
            auto_search_name = "%s.%s.search" % (AUTO_TAG, self.model_name)
            stale_searches = View.search([
                ("name", "=", auto_search_name),
                ("model", "=", self.model_name),
                ("id", "!=", self.search_view_id.id or 0),
                ("active", "=", True),
            ])
            if stale_searches:
                stale_searches.write({"active": False})

            search_vals = {
                "name": auto_search_name,
                "model": self.model_name,
                "inherit_id": search.id,
                "mode": "extension",
                "arch": self._build_search_arch(),
                "active": True,
            }
            if self.search_view_id:
                self.search_view_id.write(search_vals)
            else:
                self.search_view_id = View.create(search_vals)

        # Tag the views to tbip_revision so uninstall cleans them up, preventing
        # the same orphan pattern from happening on the next reinstall.
        self._ensure_xml_id(self.form_view_id, "form")
        if self.search_view_id:
            self._ensure_xml_id(self.search_view_id, "search")


    def _provision_fields(self):
        """Create all revision fields on the target model (idempotent).
        Batches the create into ONE call so the ORM registry is rebuilt
        once instead of once per field — apply goes from ~minutes to seconds
        on large databases."""
        self.ensure_one()
        Model = self.env[self.model_name]
        IrField = self.env["ir.model.fields"].sudo()

        # Field specs: (name, ttype, label, extra_vals)
        specs = [
            ("x_revision_number", "integer", "Revision", {}),
            ("x_unrevisioned_name", "char", "Original Reference", {}),
            ("x_revision_count", "integer", "Revision Count", {}),
            # Many2one MUST appear before the One2many that inverses it,
            # otherwise the inverse relation can't be resolved in the same
            # setup_models pass.
            ("x_current_revision_id", "many2one", "Current Revision",
             {"relation": self.model_name, "on_delete": "set null"}),
            ("x_old_revision_ids", "one2many", "Old Revisions",
             {"relation": self.model_name,
              "relation_field": "x_current_revision_id"}),
        ]

        needs_x_active_init = False
        if "active" not in Model._fields:
            specs.insert(0, ("x_active", "boolean", "Active", {"copied": True}))
            needs_x_active_init = True

        # Skip anything that already exists (idempotent re-apply).
        existing = set(IrField.search([
            ("model", "=", self.model_name),
            ("name", "in", [s[0] for s in specs]),
        ]).mapped("name"))

        to_create = []
        for name, ttype, label, extra in specs:
            if name in existing:
                continue
            vals = {
                "name": name,
                "model_id": self.model_id.id,
                "model": self.model_name,
                "field_description": label,
                "ttype": ttype,
                "state": "manual",
                "store": True,
                "copied": False,
            }
            vals.update(extra)
            to_create.append(vals)

        if to_create:
            # SINGLE create call → SINGLE setup_models → SINGLE registry rebuild
            IrField.create(to_create)

        # x_active initial value + default (only when we just created it).
        if needs_x_active_init and "x_active" not in existing:
            # Re-resolve Model after the registry rebuild so x_active is visible.
            Model = self.env[self.model_name]
            self.env.cr.execute(
                'UPDATE "%s" SET x_active = TRUE WHERE x_active IS NULL'
                % Model._table
            )
            self.env["ir.default"].set(self.model_name, "x_active", True)

    # ==================================================================
    #  Enable / Disable
    # ==================================================================
    def action_apply(self):
        """Provision everything and enable the feature for this model."""
        for cfg in self:
            cfg._validate_config()
            cfg._provision_fields()
            # ir.model.fields.create already rebuilds the registry for manual
            # fields; flush so the new columns are visible to view validation.
            self.env.flush_all()
            cfg._provision_server_action()
            self.env.flush_all()
            cfg._provision_views()
            cfg.enabled = True
        return True

    def action_disable(self):
        """Hide the buttons/filters again. Manual fields and their data are
        kept so nothing is lost."""
        for cfg in self:
            for view in (cfg.form_view_id, cfg.search_view_id):
                if view:
                    view.sudo().active = False
            cfg.enabled = False
        return True

    def _validate_config(self):
        self.ensure_one()
        Model = self.env[self.model_name]
        if self.name_field not in Model._fields:
            raise ValidationError(
                _("Reference field '%s' does not exist on %s.")
                % (self.name_field, self.model_name)
            )
        if self.require_state and self.state_field not in Model._fields:
            raise ValidationError(
                _("State field '%s' does not exist on %s.")
                % (self.state_field, self.model_name)
            )
        if self.domain:
            try:
                safe_eval(self.domain)
            except Exception:
                raise ValidationError(
                    _("The Eligibility Domain is not valid: %s") % self.domain
                )
        for line in self.line_ids:
            comodel = self.env[line.field_id.relation]
            if line.parent_field and line.parent_field not in comodel._fields:
                raise ValidationError(
                    _("Parent field '%s' does not exist on %s.")
                    % (line.parent_field, line.field_id.relation)
                )
            for pf in self._split_csv(line.preserve_fields):
                if pf not in comodel._fields:
                    raise ValidationError(
                        _("Preserve field '%s' does not exist on %s.")
                        % (pf, line.field_id.relation)
                    )

    @staticmethod
    def _split_csv(value):
        return [v.strip() for v in (value or "").split(",") if v.strip()]

    def unlink(self):
        for cfg in self:
            for view in (cfg.form_view_id, cfg.search_view_id):
                if view:
                    view.sudo().active = False
        return super().unlink()

    # ==================================================================
    #  Engine - create revision
    # ==================================================================
    def _deep_copy(self, record, extra_vals):
        """Duplicate ``record`` and its configured line fields.

        The header is copied with Odoo's native copy (handles all copy=True
        fields). The configured One2many line fields are *force*-copied
        recursively, ignoring the copy flag, so that lines defined with
        copy=False - and their nested children - are still carried over.
        """
        self.ensure_one()

        configured = {l.field_name: l for l in self.line_ids}

        default = dict(extra_vals)
        # Suppress native copy of every configured line field; we rebuild them
        # ourselves (some are copy=False, some copy=True - either way we own
        # the copy so they never get duplicated twice).
        for fname in configured:
            default[fname] = [(5, 0, 0)]

        # Preserve stored, non-copy scalar fields on the header.
        skip = set(configured) | MAGIC_FIELDS | {
            "x_old_revision_ids", "x_current_revision_id",
        }
        for fname, field in record._fields.items():
            if fname in skip or fname in extra_vals:
                continue
            if (not field.copy and field.store
                    and field.type not in ("one2many", "many2many")):
                value = record[fname]
                default[fname] = value.id if field.type == "many2one" else value

        new_record = record.copy(default)

        # Rebuild configured line fields (force copy + hierarchy + preserve).
        for line_cfg in self.line_ids:
            self._copy_lines(record, new_record, line_cfg)

        return new_record

    def _force_copy_vals(self, record, skip_fields=()):
        """Build a create-vals dict that reproduces ``record`` regardless of
        per-field copy flags, recursing into One2many children. Skips
        ORM-managed, non-stored and related fields."""
        vals = {}
        skip = set(skip_fields) | MAGIC_FIELDS
        for fname, field in record._fields.items():
            if fname in skip or not field.store or getattr(field, "related", None):
                continue
            if field.type == "one2many":
                children = record[fname]
                if children:
                    child_skip = (field.inverse_name,) if field.inverse_name else ()
                    vals[fname] = [
                        (0, 0, self._force_copy_vals(child, child_skip))
                        for child in children
                    ]
            elif field.type == "many2many":
                ids = record[fname].ids
                if ids:
                    vals[fname] = [(6, 0, ids)]
            elif field.type == "many2one":
                value = record[fname]
                vals[fname] = value.id if value else False
            else:
                vals[fname] = record[fname]
        return vals

    def _copy_lines(self, src_record, new_record, line_cfg):
        """Force-copy one configured line field onto the new record, then
        re-map the self-referential hierarchy and re-apply preserved fields."""
        fname = line_cfg.field_name
        old_lines = src_record[fname]
        if not old_lines:
            return
        Line = self.env[old_lines._name]
        inverse = src_record._fields[fname].inverse_name
        parent_field = line_cfg.parent_field
        preserve = self._split_csv(line_cfg.preserve_fields)

        old_to_new = {}
        pairs = []
        for old in old_lines:
            vals = self._force_copy_vals(
                old, skip_fields={inverse, parent_field}
            )
            vals[inverse] = new_record.id
            for pf in preserve:
                pval = old[pf]
                vals[pf] = (
                    pval.id if old._fields[pf].type == "many2one" else pval
                )
            new_line = Line.create(vals)
            old_to_new[old.id] = new_line
            pairs.append((old, new_line))

        if parent_field:
            for old, new_line in pairs:
                parent = old[parent_field]
                if parent and parent.id in old_to_new:
                    new_line.write(
                        {parent_field: old_to_new[parent.id].id}
                    )

    def create_revision(self, record, comment=None):
        """Archive ``record`` and create a new, active revision of it."""
        self.ensure_one()
        record.ensure_one()
        af = self._active_field()

        if self.require_state and record[self.state_field] != self.state_value:
            raise UserError(
                _("Only records in state '%s' can be revised.")
                % self.state_value
            )
        if self.domain:
            try:
                domain = safe_eval(self.domain)
            except Exception:
                domain = []
            if domain and not record.filtered_domain(domain):
                raise UserError(
                    _("This record does not meet the conditions required "
                      "for revision.")
                )
        if not record[af]:
            raise UserError(_("This record is already archived."))

        base_name = record["x_unrevisioned_name"] or record[self.name_field]

        # Compute new_number from the highest revision number across the whole
        # family, not just the current record's x_revision_number.  This
        # handles the restore-then-revise-again case: after 003 is restored
        # and 003-001 is archived, 003's own number is still 0 but 003-001
        # already occupies revision 1, so the next revision must be 2.
        _FamilyModel = self.env[self.model_name].with_context(active_test=False)
        _family_ids = self._get_family_ids(record) | {record.id}
        _family_recs = _FamilyModel.browse(list(_family_ids))
        new_number = max(_family_recs.mapped("x_revision_number") or [0]) + 1

        # Ensure x_unrevisioned_name is set on the source record (revision 0
        # never had it written). The restore wizard needs it to find siblings.
        if not record["x_unrevisioned_name"]:
            record.write({"x_unrevisioned_name": base_name})

        # Archive the current record first.
        record.write({af: False})

        extra = {
            "x_revision_number": new_number,
            "x_unrevisioned_name": base_name,
            "x_current_revision_id": False,
            self.name_field: "%s-%02d" % (base_name, new_number),
            af: True,
        }

        new_revision = self._deep_copy(record, extra)

        self._apply_restart(new_revision)
        # Link old <-> new.
        record.write({"x_current_revision_id": new_revision.id})
        record["x_old_revision_ids"].write(
            {"x_current_revision_id": new_revision.id}
        )

        # Chatter.
        if hasattr(record, "message_post"):
            record.message_post(
                body=_("Archived. New revision created: %s")
                     % new_revision[self.name_field]
            )
        if hasattr(new_revision, "message_post"):
            new_revision.message_post(
                body=_("Created from: %s") % record[self.name_field]
            )

        # Approval History entries on both sides of the revision swap.
        self._log_history_move(
            record,
            _("Archived and revision %s created") % new_revision[self.name_field],
            comment,
        )
        self._log_history_move(
            new_revision,
            _("Revision created from %s") % record[self.name_field],
            comment,
        )

        self._refresh_counts(base_name)

        return {
            "type": "ir.actions.act_window",
            "res_model": self.model_name,
            "res_id": new_revision.id,
            "view_mode": "form",
            "target": "current",
        }

    # ==================================================================
    #  Engine - restore
    # ==================================================================
    def _get_family_ids(self, record):
        """Return IDs of every record in the same revision family.

        Uses three strategies so the family is found even when
        x_unrevisioned_name was not yet written on older records:
          1. x_unrevisioned_name match
          2. name_field exact match (original un-revised record)
          3. x_current_revision_id / x_old_revision_ids chain walk
        """
        af = self._active_field()
        Model = self.env[self.model_name].with_context(active_test=False)
        nf = self.name_field
        family_ids = set()

        # Strategy 1 + 2: name-based
        base_name = record["x_unrevisioned_name"] or record[nf]
        if base_name:
            by_name = Model.search([
                "|",
                ("x_unrevisioned_name", "=", base_name),
                (nf, "=", base_name),
            ])
            family_ids.update(by_name.ids)

        # Strategy 3: full FK chain walk (recursive in both directions).
        # Up: every record whose x_current_revision_id points at us, and
        #     transitively their x_old_revision_ids.
        # Down: x_current_revision_id chain to the latest revision.
        def collect_old(rec, seen):
            if rec.id in seen:
                return
            seen.add(rec.id)
            if "x_old_revision_ids" in rec._fields:
                for old_rec in rec.with_context(active_test=False).x_old_revision_ids:
                    family_ids.add(old_rec.id)
                    collect_old(old_rec, seen)

        collect_old(record, set())

        if "x_current_revision_id" in record._fields:
            cur = record.x_current_revision_id
            while cur and cur.id not in family_ids:
                family_ids.add(cur.id)
                collect_old(cur, set())
                cur = cur.x_current_revision_id

        family_ids.discard(record.id)
        return family_ids

    def _resolve_restart_method(self, record):
        """Return the name of the method to call to reset the approval
        workflow on ``record``, or None.

        Priority:
          1. The configured ``restart_method`` if set and present on the
             record (explicit configuration wins).
          2. ``restart_validation`` if the record exposes it (tier validation
             convention — auto-detected so the framework works without any
             config for tier-validated models).
        """
        self.ensure_one()
        if self.restart_method and hasattr(record, self.restart_method):
            return self.restart_method
        if hasattr(record, "restart_validation"):
            return "restart_validation"
        return None

    def _apply_restart(self, record):
        """Reset the approval workflow on ``record`` using the resolved
        restart method, or fall back to writing the draft state value."""
        self.ensure_one()
        method = self._resolve_restart_method(record)
        if method:
            getattr(record.sudo(), method)()
            return True
        if self.require_state and self.draft_state_value:
            record[self.state_field] = self.draft_state_value
            return True
        return False

    # def _action_view_revisions(self, record):
    #     """Return the act_window action for the Revisions smart button.
    #
    #     Returns every record in the revision family (active + archived,
    #     via name match and FK chain walk) EXCEPT the current record.
    #
    #     The domain explicitly OR's on active=True/False — relying on
    #     ``active_test=False`` in context alone is not enough in Odoo 18
    #     because the search view can re-apply default filters that hide
    #     archived records.  This mirrors the OCA ``base.revision`` pattern
    #     used by ``old_revision_ids``.
    #     """
    #     self.ensure_one()
    #     family_ids = list(self._get_family_ids(record))
    #     af = self._active_field()
    #     if not family_ids:
    #         # Empty domain that matches nothing — avoids opening a list
    #         # view of the entire model when there are no siblings.
    #         family_ids = [0]
    #     return {
    #         "type": "ir.actions.act_window",
    #         "name": _("Revisions"),
    #         "res_model": self.model_name,
    #         "view_mode": "list,form",
    #         "domain": [
    #             ("id", "in", family_ids),
    #             "|", (af, "=", True), (af, "=", False),
    #         ],
    #         "context": {"active_test": False, "create": False},
    #         "target": "current",
    #     }

    def _action_view_revisions(self, record):
        """Return the act_window action for the Revisions smart button.

        Returns every record in the revision family (active + archived)
        EXCEPT the current record.
        """
        self.ensure_one()
        family_ids = list(self._get_family_ids(record))
        if not family_ids:
            family_ids = [0]  # match nothing rather than the whole model
        af = self._active_field()
        return {
            "type": "ir.actions.act_window",
            "name": _("Revisions"),
            "res_model": self.model_name,
            "view_mode": "list,form",
            # Belt-and-suspenders: the OR on active=True/False guarantees
            # archived records pass even when the search view re-applies a
            # default "Active" filter on top of this domain.
            "domain": [
                "&",
                ("id", "in", family_ids),
                "|", (af, "=", True), (af, "=", False),
            ],
            "context": {
                "active_test": False,
                "create": False,
                # Drop any sticky search-view filters carried over from
                # the previous view (e.g. "Active" saved as default).
                "search_disable_custom_filters": True,
            },
            "target": "current",
        }

    def _conflicts_for(self, record):
        """Return active records that conflict with ``record``.

        Always returns all ACTIVE siblings in the revision family so that
        exactly one record is active at any time after a restore.
        If conflict_field_ids are configured they are applied as an additional
        filter (preserving any existing configured behaviour).
        """
        self.ensure_one()
        af = self._active_field()

        # Always find active siblings by family membership
        family_ids = self._get_family_ids(record)
        if not family_ids:
            base_conflicts = self.env[self.model_name]
        else:
            base_conflicts = self.env[self.model_name].search([
                ("id", "in", list(family_ids)),
                (af, "=", True),
            ])

        # If conflict_field_ids are configured, also include any active records
        # matching those fields (even outside the named family).
        if self.conflict_field_ids:
            domain = [("id", "!=", record.id), (af, "=", True)]
            for field in self.conflict_field_ids:
                fname = field.name
                value = record[fname]
                if record._fields[fname].type == "many2one":
                    domain.append((fname, "=", value.id if value else False))
                else:
                    domain.append((fname, "=", value))
            field_conflicts = self.env[self.model_name].search(domain)
            return (base_conflicts | field_conflicts)

        return base_conflicts

    def restore(self, record, comment=None, conflict_ids=None):
        self.ensure_one()
        record.ensure_one()
        af = self._active_field()
        if record[af]:
            raise UserError(_("This record is already active."))

        # Always re-compute conflicts fresh using family detection.
        # Ignore pre-computed conflict_ids (may be stale or incomplete).
        conflicts = self._conflicts_for(record)
        for conflict in conflicts:
            conflict.write({af: False})
            if hasattr(conflict, "message_post"):
                conflict.message_post(
                    body=_("Archived due to restoration of: %s")
                         % record[self.name_field]
                )
            self._log_history_move(
                conflict,
                _("Archived due to restoration of %s") % record[self.name_field],
                comment,
            )

        record.write({af: True})

        # Trigger the approval restart on the restored record using the same
        # logic as create_revision.  Auto-detects restart_validation when
        # restart_method is not configured (tier validation convention).
        self._apply_restart(record)

        if hasattr(record, "message_post"):
            record.message_post(body=_("Record restored to active status."))

        if conflicts:
            names = ", ".join(c[self.name_field] for c in conflicts)
            restore_desc = _("Restored. Previous active version archived: %s") % names
        else:
            restore_desc = _("Restored to active status.")
        self._log_history_move(record, restore_desc, comment)

        base_name = record["x_unrevisioned_name"] or record[self.name_field]
        self._refresh_counts(base_name)

        return {
            "type": "ir.actions.act_window",
            "res_model": self.model_name,
            "res_id": record.id,
            "view_mode": "form",
            "target": "current",
        }

    # ==================================================================
    #  Engine - shared helpers
    # ==================================================================
    def _collect_family(self, record, seen=None):
        """Recursively collect all IDs in the revision family via FK chain."""
        if seen is None:
            seen = set()
        if record.id in seen:
            return seen
        seen.add(record.id)
        # Walk x_old_revision_ids upward (archived parents)
        for old in record.with_context(active_test=False).x_old_revision_ids:
            self._collect_family(old, seen)
        # Walk x_current_revision_id downward (newer active revision)
        cur = record.x_current_revision_id
        if cur and cur.id not in seen:
            self._collect_family(cur, seen)
        return seen

    def _refresh_counts(self, base_name):
        """Write x_revision_count on every record sharing the base reference.
        The count is the total number of sibling revisions (both active and
        archived) excluding the record itself — matching what the Revisions
        smart button now shows (all family members, not only archived ones).
        Uses both name-based and FK-chain-based family detection so all
        generations are included."""
        self.ensure_one()
        if not base_name:
            return
        Model = self.env[self.model_name].with_context(active_test=False)

        # Name-based seed
        seed_recs = Model.search(
            [
                "|",
                ("x_unrevisioned_name", "=", base_name),
                (self.name_field, "=", base_name),
            ]
        )
        # Expand to full family via FK chain
        all_ids = set()
        for rec in seed_recs:
            self._collect_family(rec, all_ids)

        all_recs = Model.browse(list(all_ids))
        total = len(all_recs)
        for rec in all_recs:
            # Each record shows the count of its siblings (family minus itself)
            rec.x_revision_count = total - 1

    def _log_history_move(self, record, description, comment):
        """Append a row to the target model's Approval History
        (history.move, via the `move_history_ids` One2many).

        No-op when the target model isn't wired to history.move — e.g.
        revision is enabled on a model outside the tier-validation
        history convention. Discovers the relation field dynamically
        via the One2many's inverse_name so it works for any model
        (budget.plan, approved.budget, account.move, ...) without
        per-model code in tbip_revision."""
        self.ensure_one()
        o2m = record._fields.get("move_history_ids")
        if not o2m or o2m.type != "one2many":
            return
        inverse = o2m.inverse_name
        History = self.env[o2m.comodel_name].sudo()

        # Next sequence within this record's existing history rows so the
        # new entry appends at the end - matches the pattern used by
        # _create_approved_budget_history_entry in tbip_approved_budget_tier_validation.
        existing = record.move_history_ids.mapped("sequence") or [0]
        next_seq = max(existing) + 1

        History.create({
            inverse: record.id,
            "sequence": next_seq,
            "description": description,
            "requested_by": self.env.uid,
            "done_by": self.env.uid,
            "validation_date": fields.Datetime.now(),
            "comment": comment or "",
        })