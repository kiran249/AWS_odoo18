import logging

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL
from odoo.tools.safe_eval import datetime, dateutil, safe_eval, time
from odoo.tools.sql import column_exists, table_exists

from .presets import (
    DEFAULT_MODULE_PREFIXES,
    EXCLUDED_MODELS,
    MASTER_MODELS,
    PARAM_MODULE_PREFIXES,
    TRANSACTION_MODELS,
)

_logger = logging.getLogger(__name__)

SYSTEM_GROUP = "base.group_system"

# PostgreSQL confdeltype values that make a DELETE fail while rows still point
# to the deleted row: RESTRICT and NO ACTION. CASCADE / SET NULL never block.
BLOCKING_DELETE_RULES = ("r", "a")

# Tables that point to any record through a (model, res_id) pair, per profile
# option. They have no foreign key, so a raw DELETE leaves them orphaned.
RELATED_TABLES = {
    "clean_chatter": [
        ("mail_message", "model", "res_id"),
        ("mail_followers", "res_model", "res_id"),
        ("mail_activity", "res_model", "res_id"),
    ],
    "clean_attachments": [
        ("ir_attachment", "res_model", "res_id"),
    ],
    "clean_tier_reviews": [
        ("tier_review", "model", "res_id"),
    ],
    "clean_auth_documents": [
        ("auth_document_record", "res_model", "res_id"),
    ],
}


def _check_system_user(env):
    if not env.user.has_group(SYSTEM_GROUP):
        raise AccessError(_("Only Settings administrators can remove data."))


class TbipRemoveDataProfile(models.Model):
    """A named set of models to delete together, in one transaction.

    Each run evaluates the line domains, orders the tables so that the
    referencing ones go first, refuses to start while rows outside the
    selection still block the deletion, and rolls the whole profile back on
    any error: a profile is removed completely or not at all.
    """

    _name = "tbip.remove.data.profile"
    _description = "Removal Profile"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text()
    preset_key = fields.Char(readonly=True, copy=False, index=True,
                             help="Set on the profiles created from the TBIP presets; "
                                  "used to refresh them without creating duplicates.")
    include_in_remove_all = fields.Boolean(
        string="Include in Remove All",
        help="Run this profile, before the core steps, when "
             "'Delete All Transactions Except Master Data' is pressed.")
    line_ids = fields.One2many("tbip.remove.data.line", "profile_id", string="Models",
                               context={"active_test": False})
    line_count = fields.Integer(compute="_compute_line_count")
    sequence_ids = fields.Many2many("ir.sequence", string="Sequences to Reset",
                                    help="Reset to 1, date ranges included, after a successful run.")
    clean_chatter = fields.Boolean(string="Messages, Followers & Activities", default=True)
    clean_attachments = fields.Boolean(string="Attachments", default=True)
    clean_tier_reviews = fields.Boolean(string="Tier Reviews", default=True)
    clean_auth_documents = fields.Boolean(string="Supporting Documents", default=True)
    check_result = fields.Text(readonly=True, copy=False)
    log_ids = fields.One2many("tbip.remove.data.log", "profile_id")
    log_count = fields.Integer(compute="_compute_log_count")

    _sql_constraints = [
        ("preset_key_uniq", "unique(preset_key)", "A preset can only be loaded once."),
    ]

    @api.depends("line_ids")
    def _compute_line_count(self):
        for profile in self:
            profile.line_count = len(profile.line_ids)

    @api.depends("log_ids")
    def _compute_log_count(self):
        for profile in self:
            profile.log_count = len(profile.log_ids)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_check(self):
        _check_system_user(self.env)
        for profile in self:
            profile.check_result = profile._tbip_check_report()
        return True

    def action_run(self):
        _check_system_user(self.env)
        Log = self.env["tbip.remove.data.log"]
        action = False
        for profile in self:
            stats = Log._tbip_new_stats()
            profile._tbip_execute(stats)
            action = Log._tbip_log_and_notify(_("Remove Data: %s", profile.name), stats, profile)
        return action

    def action_auto_order(self):
        """Renumber the lines in the order a run would delete them."""
        _check_system_user(self.env)
        for profile in self:
            plan = profile._tbip_plan()
            plan = profile._tbip_order(plan, profile._tbip_foreign_keys(plan))
            for index, step in enumerate(plan, start=1):
                step["line"].sequence = index * 10
        return True

    def action_view_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Logs"),
            "res_model": "tbip.remove.data.log",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.id)],
        }

    def action_add_module_models(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Add Models from Modules"),
            "res_model": "tbip.remove.data.add.models",
            "view_mode": "form",
            "target": "new",
            "context": {"default_profile_id": self.id},
        }

    def action_load_presets(self):
        # not @api.model: the list header button passes the selected ids
        _check_system_user(self.env)
        self._tbip_load_presets()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Load / Refresh Modules"),
                "message": _("Module profiles updated with the installed models (%s).",
                             ", ".join("%s*" % prefix for prefix in self._tbip_module_prefixes())),
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    # ------------------------------------------------------------------
    # Module profiles
    # ------------------------------------------------------------------

    @api.model
    def _tbip_module_prefixes(self):
        value = self.env["ir.config_parameter"].sudo().get_param(
            PARAM_MODULE_PREFIXES, DEFAULT_MODULE_PREFIXES)
        return [prefix.strip() for prefix in value.split(",") if prefix.strip()]

    @api.model
    def _tbip_prefix_models(self, modules):
        """Non-transient models with a table defined by the given modules."""
        names = set(modules.mapped("name"))
        model_ids = self.env["ir.model.data"].sudo().search([
            ("model", "=", "ir.model"), ("module", "in", list(names)),
        ]).mapped("res_id")
        result = self.env["ir.model"]
        for record in self.env["ir.model"].sudo().browse(model_ids).filtered(lambda m: not m.transient):
            if record.model not in self.env:
                continue
            model = self.env[record.model]
            if model._abstract or not model._auto or model._original_module not in names:
                continue
            result |= record
        return result

    @api.model
    def _tbip_load_presets(self):
        """Create or complete one profile per module prefix (tbip_, zb_, ...).

        Only adds what is missing: models and sequences installed since the
        last load. Lines changed by hand (active flag, domain) are kept.
        """
        Profile = self.sudo().with_context(active_test=False)
        prefixes = self._tbip_module_prefixes()
        keys = ["prefix:%s" % prefix for prefix in prefixes]
        # profiles of a prefix removed from the parameter, or of the former
        # hard-coded TBIP presets, are archived rather than deleted
        Profile.search([("preset_key", "!=", False), ("preset_key", "not in", keys)]).write({
            "active": False,
            "include_in_remove_all": False,
        })
        for index, prefix in enumerate(prefixes, start=1):
            key = "prefix:%s" % prefix
            modules = self.env["ir.module.module"].sudo().search([
                ("state", "=", "installed"), ("name", "=like", prefix.replace("_", "\\_") + "%"),
                ("name", "!=", "tbip_data_remove_enhancement"),
            ])
            profile = Profile.search([("preset_key", "=", key)], limit=1)
            if not profile:
                profile = Profile.create({
                    "name": _("%s* Modules", prefix),
                    "sequence": index * 10,
                    "description": _("Models defined by the installed %s* modules. Known "
                                     "transaction models are active, master data and new "
                                     "models are inactive until reviewed.", prefix),
                    "preset_key": key,
                    "include_in_remove_all": True,
                })
            existing = set(profile.line_ids.mapped("model_id.model"))
            line_commands = []
            for model in self._tbip_prefix_models(modules).sorted("model"):
                if model.model in existing or model.model in EXCLUDED_MODELS:
                    continue
                if model.model in TRANSACTION_MODELS:
                    active, note = True, False
                elif model.model in MASTER_MODELS:
                    active, note = False, _("Master data: kept")
                else:
                    active, note = False, _("New model: review, activate if it is a transaction")
                line_commands.append(Command.create({
                    "model_id": model.id, "active": active, "note": note,
                }))
            profile.write({"line_ids": line_commands})
            # sequences shipped by these modules that number a deleted model:
            # the code is the model name, optionally behind "tbip." / "zb."
            deleted = {line.model_id.model for line in profile.line_ids if line.active}
            code_prefix = prefix.rstrip("_") + "."
            sequence_ids = self.env["ir.model.data"].sudo().search([
                ("model", "=", "ir.sequence"), ("module", "in", modules.mapped("name")),
            ]).mapped("res_id")
            sequences = self.env["ir.sequence"].sudo().browse(sequence_ids).exists().filtered(
                lambda seq: seq.code and (seq.code in deleted
                                          or seq.code.removeprefix(code_prefix) in deleted)
            ) - profile.sequence_ids
            profile.write({"sequence_ids": [Command.link(sequence.id) for sequence in sequences]})
            if line_commands:
                profile.action_auto_order()

    # ------------------------------------------------------------------
    # Engine
    # ------------------------------------------------------------------

    def _tbip_plan(self):
        """One step per installed, active line: model, table and ids subquery."""
        self.ensure_one()
        plan = []
        tables = set()
        for line in self.line_ids.filtered("active").sorted(lambda l: (l.sequence, l.id)):
            model = line._tbip_model()
            if model is None or model._table in tables:
                continue
            tables.add(model._table)
            domain = line._tbip_domain()
            if domain:
                ids = model.sudo().with_context(active_test=False)._search(domain).subselect()
            else:
                ids = SQL("(SELECT id FROM %s)", SQL.identifier(model._table))
            plan.append({
                "line": line,
                "model": model._name,
                "table": model._table,
                "ids": ids,
                "filtered": bool(domain),
            })
        return plan

    def _tbip_foreign_keys(self, plan):
        """Every foreign key pointing to one of the plan tables."""
        if not plan:
            return []
        self.env.cr.execute(SQL(
            """
            SELECT src.relname, att.attname, dst.relname, con.confdeltype, NOT att.attnotnull
              FROM pg_constraint con
              JOIN pg_class src ON src.oid = con.conrelid
              JOIN pg_class dst ON dst.oid = con.confrelid
              JOIN pg_namespace ns ON ns.oid = dst.relnamespace
              JOIN pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = con.conkey[1]
             WHERE con.contype = 'f'
               AND ns.nspname = current_schema()
               AND dst.relname IN %s
            """,
            tuple(step["table"] for step in plan),
        ))
        return [
            {"src": src, "col": col, "dst": dst, "rule": rule, "nullable": nullable}
            for src, col, dst, rule, nullable in self.env.cr.fetchall()
        ]

    @api.model
    def _tbip_order(self, plan, fks):
        """Referencing tables first; line sequence breaks ties and cycles."""
        tables = {step["table"] for step in plan}
        children = {table: set() for table in tables}
        for fk in fks:
            if fk["src"] in tables and fk["src"] != fk["dst"]:
                children[fk["dst"]].add(fk["src"])
        ordered, done, todo = [], set(), list(plan)
        while todo:
            index = next((i for i, step in enumerate(todo) if children[step["table"]] <= done), 0)
            step = todo.pop(index)
            ordered.append(step)
            done.add(step["table"])
        return ordered

    def _tbip_blockers(self, plan, fks):
        """Rows that would make the run fail, as (message, row count)."""
        by_table = {step["table"]: step for step in plan}
        position = {step["table"]: index for index, step in enumerate(plan)}
        blockers = []
        for fk in fks:
            if fk["rule"] not in BLOCKING_DELETE_RULES or fk["dst"] not in by_table:
                continue
            src_step = by_table.get(fk["src"])
            target = by_table[fk["dst"]]
            if src_step and not src_step["filtered"]:
                # the whole referencing table goes: only the order can fail
                if (position[fk["src"]] >= position[fk["dst"]]
                        and not fk["nullable"]):
                    blockers.append((_("%(src)s.%(col)s -> %(dst)s: circular reference on a "
                                       "required column, cannot be ordered",
                                       src=fk["src"], col=fk["col"], dst=fk["dst"]), 0))
                continue
            query = SQL("SELECT count(*) FROM %s WHERE %s IN %s",
                        SQL.identifier(fk["src"]), SQL.identifier(fk["col"]), target["ids"])
            if src_step:
                query = SQL("%s AND id NOT IN %s", query, src_step["ids"])
            self.env.cr.execute(query)
            count = self.env.cr.fetchone()[0]
            if count:
                blockers.append((_("%(src)s.%(col)s -> %(dst)s: %(count)s kept row(s) still "
                                   "point to rows being deleted",
                                   src=fk["src"], col=fk["col"], dst=fk["dst"], count=count), count))
        return blockers

    def _tbip_count(self, step):
        if step["filtered"]:
            query = SQL("SELECT count(*) FROM %s WHERE id IN %s", SQL.identifier(step["table"]), step["ids"])
        else:
            query = SQL("SELECT count(*) FROM %s", SQL.identifier(step["table"]))
        self.env.cr.execute(query)
        return self.env.cr.fetchone()[0]

    def _tbip_related_specs(self):
        """(table, model column, id column) of the enabled related cleanups."""
        cr = self.env.cr
        specs = []
        for option, tables in RELATED_TABLES.items():
            if not self[option]:
                continue
            for table, model_col, id_col in tables:
                if (table_exists(cr, table) and column_exists(cr, table, model_col)
                        and column_exists(cr, table, id_col)):
                    specs.append((table, model_col, id_col))
        return specs

    def _tbip_release_references(self, step, by_table, position, fks):
        """Clear nullable blocking columns of rows deleted after this table.

        Needed for self references (parent_id) and reference cycles, where
        no delete order works. Only rows that are themselves deleted later
        are touched; kept rows are reported as blockers beforehand.
        """
        cr = self.env.cr
        for fk in fks:
            if (fk["dst"] != step["table"] or fk["rule"] not in BLOCKING_DELETE_RULES
                    or not fk["nullable"] or fk["src"] not in position
                    or position[fk["src"]] < position[step["table"]]):
                continue
            cr.execute(SQL(
                "UPDATE %s SET %s = NULL WHERE %s IN %s AND id IN %s",
                SQL.identifier(fk["src"]), SQL.identifier(fk["col"]), SQL.identifier(fk["col"]),
                step["ids"], by_table[fk["src"]]["ids"],
            ))

    def _tbip_clean_related(self, step, specs, rows):
        cr = self.env.cr
        for table, model_col, id_col in specs:
            cr.execute(SQL(
                "DELETE FROM %s WHERE %s = %s AND %s IN %s",
                SQL.identifier(table), SQL.identifier(model_col), step["model"],
                SQL.identifier(id_col), step["ids"],
            ))
            if cr.rowcount:
                rows.append(("%s / %s (%s)" % (self.name, step["model"], table), cr.rowcount))

    def _tbip_delete(self, step):
        cr = self.env.cr
        if step["filtered"]:
            cr.execute(SQL("DELETE FROM %s WHERE id IN %s", SQL.identifier(step["table"]), step["ids"]))
        else:
            cr.execute(SQL("DELETE FROM %s", SQL.identifier(step["table"])))
        return cr.rowcount

    def _tbip_reset_sequences(self):
        sequences = self.sequence_ids.sudo()
        if sequences:
            sequences.write({"number_next": 1})
            sequences.date_range_ids.write({"number_next": 1})

    def _tbip_execute(self, stats):
        """Run the profile in one savepoint and commit it; errors go to stats.

        Returns True when the profile was removed, False when it was rolled
        back (then nothing of it is deleted).
        """
        self.ensure_one()
        _check_system_user(self.env)
        cr = self.env.cr
        rows = []
        self.env.flush_all()
        try:
            with cr.savepoint():
                plan = self._tbip_plan()
                if not plan:
                    # e.g. a TBIP preset whose modules are not installed
                    return True
                fks = self._tbip_foreign_keys(plan)
                plan = self._tbip_order(plan, fks)
                blockers = self._tbip_blockers(plan, fks)
                if blockers:
                    raise UserError(_("Blocked, nothing deleted:\n%s",
                                      "\n".join(message for message, __ in blockers)))
                by_table = {step["table"]: step for step in plan}
                position = {step["table"]: index for index, step in enumerate(plan)}
                specs = self._tbip_related_specs()
                for step in plan:
                    self._tbip_release_references(step, by_table, position, fks)
                    self._tbip_clean_related(step, specs, rows)
                    rows.append(("%s / %s" % (self.name, step["model"]), self._tbip_delete(step)))
                self._tbip_reset_sequences()
        except Exception as error:  # noqa: BLE001 - any failure rolls the profile back
            _logger.warning("remove data profile %s rolled back: %s", self.name, error)
            stats["errors"].append(_("%(profile)s (rolled back): %(error)s",
                                     profile=self.name, error=error))
            self.env.invalidate_all()
            return False
        cr.commit()
        self.env.invalidate_all()
        stats["rows"].extend(rows)
        return True

    def _tbip_check_report(self):
        """Dry run: order, row counts and blockers, nothing is changed."""
        self.ensure_one()
        plan = self._tbip_plan()
        skipped = self.line_ids.filtered(lambda l: l.active and l._tbip_model() is None)
        lines = []
        if not plan:
            lines.append(_("No installed model to remove."))
        else:
            fks = self._tbip_foreign_keys(plan)
            plan = self._tbip_order(plan, fks)
            lines.append(_("Delete order (rows):"))
            for index, step in enumerate(plan, start=1):
                lines.append("  %s. %s [%s]: %s%s" % (
                    index, step["model"], step["table"], self._tbip_count(step),
                    _(" (filtered)") if step["filtered"] else ""))
            blockers = self._tbip_blockers(plan, fks)
            lines.append("")
            if blockers:
                lines.append(_("BLOCKERS - the run would be refused:"))
                lines.extend("  - %s" % message for message, __ in blockers)
            else:
                lines.append(_("No blocking reference found."))
            cleared = sorted({
                "%s.%s" % (fk["src"], fk["col"]) for fk in fks
                if fk["rule"] == "n" and fk["src"] not in {step["table"] for step in plan}
            })
            if cleared:
                lines.append("")
                lines.append(_("Kept records whose link is emptied (ON DELETE SET NULL):"))
                lines.extend("  - %s" % name for name in cleared)
        if skipped:
            lines.append("")
            lines.append(_("Skipped, not installed: %s", ", ".join(skipped.mapped("model_id.model"))))
        if self.sequence_ids:
            lines.append("")
            lines.append(_("Sequences reset to 1: %s", ", ".join(
                "%s (%s)" % (seq.name, seq.code or seq.prefix or "") for seq in self.sequence_ids.sudo())))
        return "\n".join(lines)

    @api.model
    def _tbip_clean_orphans(self, stats):
        """Delete (model, res_id) links whose record no longer exists.

        Covers what the coretbip_data_remove steps leave behind, e.g. tier
        reviews and supporting documents of deleted journal entries.
        """
        _check_system_user(self.env)
        cr = self.env.cr
        self.env.flush_all()
        for table, model_col, id_col in [spec for specs in RELATED_TABLES.values() for spec in specs]:
            if not (table_exists(cr, table) and column_exists(cr, table, model_col)
                    and column_exists(cr, table, id_col)):
                continue
            cr.execute(SQL("SELECT DISTINCT %s FROM %s WHERE %s IS NOT NULL AND %s <> 0",
                           SQL.identifier(model_col), SQL.identifier(table),
                           SQL.identifier(id_col), SQL.identifier(id_col)))
            for (model_name,) in cr.fetchall():
                if not model_name or model_name not in self.env:
                    continue
                model = self.env[model_name]
                if model._abstract or not model._auto:
                    continue
                try:
                    with cr.savepoint():
                        cr.execute(SQL(
                            """
                            DELETE FROM %(table)s rel
                             WHERE rel.%(model_col)s = %(model)s
                               AND rel.%(id_col)s <> 0
                               AND NOT EXISTS (SELECT 1 FROM %(target)s t WHERE t.id = rel.%(id_col)s)
                            """,
                            table=SQL.identifier(table), model_col=SQL.identifier(model_col),
                            id_col=SQL.identifier(id_col), model=model_name,
                            target=SQL.identifier(model._table),
                        ))
                        if cr.rowcount:
                            stats["rows"].append(("orphans %s / %s" % (table, model_name), cr.rowcount))
                except Exception as error:  # noqa: BLE001
                    stats["errors"].append(_("orphans %(table)s / %(model)s: %(error)s",
                                             table=table, model=model_name, error=error))
        cr.commit()
        self.env.invalidate_all()


class TbipRemoveDataLine(models.Model):
    _name = "tbip.remove.data.line"
    _description = "Removal Profile Model"
    _order = "profile_id, sequence, id"

    profile_id = fields.Many2one("tbip.remove.data.profile", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    model_id = fields.Many2one("ir.model", string="Model", required=True, ondelete="cascade",
                               domain=[("transient", "=", False)])
    model_name = fields.Char(related="model_id.model", string="Technical Name", store=True)
    module_names = fields.Char(related="model_id.modules", string="Modules")
    table_name = fields.Char(compute="_compute_table_state", string="Table")
    state = fields.Selection([
        ("ready", "Ready"),
        ("missing", "Not Installed / No Table"),
    ], compute="_compute_table_state")
    domain = fields.Char(default="[]",
                         help="Only the matching records are deleted. Empty: the whole table.")
    record_count = fields.Integer(compute="_compute_record_count", string="Records")
    note = fields.Char()

    _sql_constraints = [
        ("profile_model_uniq", "unique(profile_id, model_id)", "A model can only be listed once per profile."),
    ]

    def _tbip_model(self):
        """The model registry entry, or None when it has no table to empty."""
        self.ensure_one()
        name = self.model_id.model
        if not name or name not in self.env:
            return None
        model = self.env[name]
        if model._abstract or model._transient or not model._auto:
            return None
        return model

    def _tbip_domain(self):
        self.ensure_one()
        return safe_eval(self.domain or "[]", {
            "uid": self.env.uid,
            "datetime": datetime,
            "time": time,
            "relativedelta": dateutil.relativedelta.relativedelta,
        })

    @api.depends("model_id")
    def _compute_table_state(self):
        for line in self:
            model = line._tbip_model() if line.model_id else None
            line.table_name = model._table if model is not None else False
            line.state = "ready" if model is not None else "missing"

    @api.depends("model_id", "domain")
    def _compute_record_count(self):
        for line in self:
            model = line._tbip_model() if line.model_id else None
            count = 0
            if model is not None:
                try:
                    count = model.sudo().with_context(active_test=False).search_count(line._tbip_domain())
                except Exception:  # noqa: BLE001 - an invalid domain is reported by the constraint
                    count = 0
            line.record_count = count

    @api.constrains("domain", "model_id")
    def _check_domain(self):
        for line in self:
            model = line._tbip_model()
            if model is None:
                continue
            try:
                model.sudo().with_context(active_test=False)._search(line._tbip_domain())
            except Exception as error:  # noqa: BLE001
                raise ValidationError(_("Invalid domain for %(model)s: %(error)s",
                                        model=line.model_id.model, error=error)) from error
