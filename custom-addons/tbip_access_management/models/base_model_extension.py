# -*- coding: utf-8 -*-
import logging
import threading
from lxml import etree
from odoo import models, api, SUPERUSER_ID
from odoo.tools.safe_eval import safe_eval
from odoo.tools.sql import column_exists, create_index, make_index_name

_logger = logging.getLogger(__name__)

# Re-entrancy guards (per thread). They only protect the *rule loading* step,
# never the user's query itself, so they cannot hide a required check.
_tbip_search_guard = threading.local()
_tbip_access_guard = threading.local()

# Positive-only cache of table existence, keyed by (dbname, table_name).
# Kept as a plain dict because tbip_access_rule._tbip_bust_cache() calls
# .clear() on it.
_tbip_table_exists_cache = {}

# Key under which per-transaction rule data is stored in cr.cache
# (Odoo 18 Cursor.cache: a dict owned by the cursor, deleted on close).
_TBIP_CR_CACHE_KEY = 'tbip_access_management'


def _tbip_table_exists(cr, table_name):
    """
    Check if a PostgreSQL table exists in the cursor's database.

    Only positive answers are cached: during the first install the table does
    not exist yet, and caching ``False`` would keep access rules disabled in
    that worker until restart. The key includes the database name so that a
    multi-database server never reuses another database's answer (which would
    make the next raw query fail with UndefinedTable and abort the transaction).
    """
    key = (cr.dbname, table_name)
    if _tbip_table_exists_cache.get(key):
        return True
    cr.execute(
        "SELECT 1 FROM pg_class WHERE relname = %s AND relkind IN ('r', 'p') LIMIT 1",
        (table_name,)
    )
    exists = bool(cr.fetchone())
    if exists:
        _tbip_table_exists_cache[key] = True
    return exists


def _rule_applies(rule, uid, company_id, user_group_ids):
    # Unused here; kept for backward compatibility with any importer.
    if rule.company_ids and company_id not in rule.company_ids.ids:
        return False
    user_match = uid in rule.user_ids.ids
    group_match = bool(set(rule.group_ids.ids) & set(user_group_ids))
    return user_match or group_match


def _tbip_tx_cache(cr):
    """
    Per-transaction cache living in ``cr.cache``.

    It is emptied on commit and on rollback (including Odoo's read-only ->
    read-write retry and serialization retries) via the cursor's own hooks.
    The hooks close over the dict object itself and never touch ``cr`` again,
    so they are safe even while the cursor is being closed.
    """
    state = cr.cache.get(_TBIP_CR_CACHE_KEY)
    if state is None:
        state = cr.cache[_TBIP_CR_CACHE_KEY] = {}
    if not state.get('__hooked__'):
        def _reset(state=state):
            state.clear()   # also drops '__hooked__' so hooks get re-added
        cr.postcommit.add(_reset)
        cr.postrollback.add(_reset)
        state['__hooked__'] = True
    return state


def _tbip_user_context(env):
    """
    Return ``(user_found, company_id, group_ids, rule_ids)`` for env.uid.

    Same raw SQL as before (no ORM => no recursion), but executed at most once
    per uid per transaction instead of on every _search()/get_views() call.
    Every statement is fully fetched before returning, so no caller can ever
    observe a half-consumed cursor.
    """
    cache = _tbip_tx_cache(env.cr)
    key = ('user_ctx', env.uid)
    if key not in cache:
        cr = env.cr
        uid = env.uid
        cr.execute("SELECT company_id FROM res_users WHERE id = %s", (uid,))
        row = cr.fetchone()
        company_id = row[0] if row else False

        cr.execute("SELECT gid FROM res_groups_users_rel WHERE uid = %s", (uid,))
        group_ids = tuple(r[0] for r in cr.fetchall())

        cr.execute(
            """SELECT r.id FROM tbip_access_rule r
               JOIN tbip_access_rule_user_rel rel ON rel.rule_id = r.id
               WHERE rel.user_id = %s AND r.active = TRUE
               UNION
               SELECT r.id FROM tbip_access_rule r
               JOIN tbip_access_rule_group_rel rel ON rel.rule_id = r.id
               WHERE rel.group_id = ANY(%s) AND r.active = TRUE""",
            (uid, list(group_ids) or [0])
        )
        rule_ids = tuple(sorted(r[0] for r in cr.fetchall()))
        cache[key] = (bool(row), company_id, group_ids, rule_ids)
    return cache[key]


def _tbip_domain_expressions(env, rule_ids):
    """
    Return ``{model_name: [domain_expression, ...]}`` for the given rules.

    Loaded with one SQL query (cached per transaction) instead of walking
    ``rule.domain_line_ids`` through the ORM inside _search(), so evaluating
    the rules never triggers another _search()/search_fetch() while the outer
    query is still being built.
    """
    if not rule_ids:
        return {}
    cache = _tbip_tx_cache(env.cr)
    key = ('domain_exprs', rule_ids)
    if key not in cache:
        result = {}
        if _tbip_table_exists(env.cr, 'tbip_access_rule_domain'):
            # Pending ORM writes on rule lines (same transaction) must be
            # visible to the raw query below.
            env['tbip.access.rule.domain'].flush_model(
                ['rule_id', 'model_id', 'domain_expression'])
            env.cr.execute(
                """SELECT m.model, d.domain_expression
                   FROM tbip_access_rule_domain d
                   JOIN ir_model m ON m.id = d.model_id
                   WHERE d.rule_id = ANY(%s)
                   ORDER BY d.rule_id, d.id""",
                (list(rule_ids),)
            )
            for model_name, expr in env.cr.fetchall():
                result.setdefault(model_name, []).append(expr)
        cache[key] = result
    return cache[key]


# Hierarchical domains (child_of / parent_of) on a model WITHOUT
# _parent_store are expanded by Odoo with one search per hierarchy level on
# the parent field. tbip_access_management filters every search (sudo()
# included), so these searches run very often; without an index on the parent
# field each one is a full table scan, and on large hierarchies one request can
# run for minutes. init() below therefore indexes the parent field of EVERY
# such model automatically. No model needs to be listed by hand.
#
# Optional extra columns to index, only for special cases the automatic rule
# does not cover: {model_name: [column, ...]}
_TBIP_EXTRA_INDEXES = {}


class BaseModelExtension(models.AbstractModel):
    _inherit = 'base'

    # ─────────────────────────────────────────────────────────────────────────
    # init — runs at install/upgrade for every model (this module inherits
    # 'base', so upgrading tbip_access_management re-initialises all models)
    # ─────────────────────────────────────────────────────────────────────────
    def _tbip_columns_to_index(self):
        """Columns of this model that should be indexed for fast hierarchy
        searches. Fields Odoo already indexes (index=True) are left to Odoo."""
        columns = list(_TBIP_EXTRA_INDEXES.get(self._name, []))
        parent_field = self._fields.get(self._parent_name or 'parent_id')
        if (parent_field is not None
                and not self._parent_store          # parent_path is used then
                and parent_field.type == 'many2one'
                and parent_field.comodel_name == self._name
                and parent_field.store
                and not parent_field.index):
            columns.append(parent_field.name)
        return columns

    def init(self):
        super().init()
        if self._abstract or not self._auto or self._table_query:
            return
        for column in self._tbip_columns_to_index():
            if column_exists(self.env.cr, self._table, column):
                # Same name Odoo would use for index=True, so Odoo reuses it
                # (and keeps it) instead of creating a duplicate. Skipped if
                # it already exists.
                create_index(
                    self.env.cr,
                    make_index_name(self._table, column),
                    self._table,
                    [f'"{column}"'],
                )

    # ─────────────────────────────────────────────────────────────────────────
    # get_views
    # ─────────────────────────────────────────────────────────────────────────
    @api.model
    def get_views(self, views, options=None):
        result = super().get_views(views, options=options)
        uid = self.env.uid
        if uid == 1:
            return result

        # Skip our own rule models
        _SKIP = {
            'tbip.access.rule', 'tbip.access.rule.menu',
            'tbip.access.rule.model', 'tbip.access.rule.field',
            'tbip.access.rule.domain', 'tbip.access.rule.button',
            'tbip.access.rule.tab', 'tbip.access.rule.filter',
        }
        if self._name in _SKIP:
            return result

        # Guard: table may not exist yet during first install
        if not _tbip_table_exists(self.env.cr, 'tbip_access_rule'):
            return result

        # Raw SQL (cached per transaction) — avoid ORM recursion
        user_found, company_id, user_group_ids, rule_ids = \
            _tbip_user_context(self.env)
        if not user_found or not rule_ids:
            return result

        rules = self.env['tbip.access.rule'].sudo().browse(rule_ids)
        model_name = self._name

        is_readonly = any(r.read_only for r in rules)
        hide_import = any(r.hide_import for r in rules)
        hide_duplicate = any(r.hide_duplicate for r in rules)

        for view_type, view_data in result.get('views', {}).items():
            arch_str = view_data.get('arch')
            if not arch_str:
                continue
            try:
                arch = etree.fromstring(arch_str)
            except Exception:
                continue

            modified = False

            # ── Field rules ───────────────────────────────────────────
            # In Odoo 18, view modifiers (invisible/readonly/required) are
            # Python expressions. We must pop any pre-existing expression
            # from the base arch before overwriting, otherwise our value
            # can be silently combined/overridden. Also: `required` only
            # makes sense on editable views (form); on lists it's a no-op
            # unless the list is editable.
            for rule in rules:
                for line in rule.field_line_ids.filtered(
                        lambda l: l.model_id.model == model_name):
                    fname = line.field_id.name
                    if not fname:
                        continue
                    rtype = line.restriction_type
                    for node in arch.xpath(f'//field[@name="{fname}"]'):
                        if rtype == 'hide':
                            # Wipe any existing expression, then hide.
                            node.attrib.pop('invisible', None)
                            node.attrib.pop('column_invisible', None)
                            node.set('invisible', '1')
                            # On list views, column_invisible controls the
                            # column header visibility too.
                            if view_type == 'list':
                                node.set('column_invisible', '1')
                        elif rtype == 'readonly':
                            # Force readonly, dropping any conditional expr.
                            node.attrib.pop('readonly', None)
                            node.set('readonly', '1')
                            # readonly + required together is nonsense.
                            node.attrib.pop('required', None)
                        elif rtype == 'required':
                            # Required only meaningful on editable contexts.
                            # Applying on form; safe no-op elsewhere.
                            node.attrib.pop('required', None)
                            # A field can't be required AND readonly.
                            node.attrib.pop('readonly', None)
                            node.set('required', '1')
                        modified = True

            # ── Button rules ──────────────────────────────────────────
            for rule in rules:
                for line in rule.button_line_ids.filtered(
                        lambda l: l.model_id.model == model_name):
                    nodes = []
                    if line.button_name:
                        nodes = arch.xpath(
                            f'//button[@name="{line.button_name}"]'
                        )
                    if not nodes and line.button_string:
                        nodes = arch.xpath(
                            f'//button[@string="{line.button_string}"]'
                        )
                    for node in nodes:
                        node.set('invisible', '1')
                        modified = True

            # ── Tab rules ─────────────────────────────────────────────
            for rule in rules:
                for line in rule.tab_line_ids.filtered(
                        lambda l: l.model_id.model == model_name):
                    nodes = []
                    if line.page_name:
                        nodes = arch.xpath(
                            f'//page[@name="{line.page_name}"]'
                        )
                    if not nodes and line.page_string:
                        nodes = arch.xpath(
                            f'//page[@string="{line.page_string}"]'
                        )
                    for node in nodes:
                        node.set('invisible', '1')
                        modified = True

            # ── Chatter ───────────────────────────────────────────────
            for rule in rules:
                if rule.hide_chatter:
                    for node in (arch.xpath('//div[@class="oe_chatter"]')
                                 + arch.xpath('//chatter')):
                        node.set('invisible', '1')
                        modified = True

            # ── Read-only user ────────────────────────────────────────
            if is_readonly and view_type == 'form':
                for node in arch.xpath('//field'):
                    node.set('readonly', '1')
                for node in arch.xpath('//button[@type="object"]'):
                    node.set('invisible', '1')
                modified = True

            if hide_import:
                for node in arch.xpath('//button[@name="import_file"]'):
                    node.set('invisible', '1')
                    modified = True

            if hide_duplicate:
                for node in arch.xpath('//button[@name="copy"]'):
                    node.set('invisible', '1')
                    modified = True

            # ── Model-level access (model_line_ids UI flags) ──────────────
            for rule in rules:
                for line in rule.model_line_ids.filtered(
                        lambda l: l.model_id.model == model_name):
                    if line.model_readonly or is_readonly:
                        if view_type == 'form':
                            for node in arch.xpath('//form'):
                                node.set('edit', 'false')
                                node.set('create', 'false')
                            for node in arch.xpath('//button[@type="object"]'):
                                node.set('invisible', '1')
                        if view_type == 'list':
                            for node in arch.xpath('//list'):
                                node.set('edit', 'false')
                                node.set('create', 'false')
                        if view_type == 'kanban':
                            for node in arch.xpath('//kanban'):
                                node.set('edit', 'false')
                                node.set('create', 'false')
                        modified = True
                    if line.hide_create:
                        for node in (arch.xpath('//form') + arch.xpath('//list')
                                     + arch.xpath('//kanban')):
                            node.set('create', 'false')
                        modified = True
                    if line.hide_delete:
                        for node in (arch.xpath('//form') + arch.xpath('//list')):
                            node.set('delete', 'false')
                        modified = True
                    if line.hide_duplicate_model:
                        for node in arch.xpath('//form'):
                            node.set('duplicate', 'false')
                        modified = True

            # ── Filter / Group By hiding (search view only) ──────────────
            # In Odoo 18 search views, invisible attribute is ignored on
            # <filter> nodes. We must REMOVE the node from the arch entirely.
            if view_type == 'search':
                for rule in rules:
                    for line in rule.filter_line_ids.filtered(
                            lambda l: l.model_id.model == model_name):
                        # Remove filter node by name
                        if line.filter_name:
                            for node in arch.xpath(
                                    f'//filter[@name="{line.filter_name}"]'):
                                node.getparent().remove(node)
                                modified = True
                        # Remove group-by node by name
                        if line.group_by_name:
                            for node in arch.xpath(
                                    f'//filter[@name="{line.group_by_name}"]'):
                                node.getparent().remove(node)
                                modified = True
                        # Hide entire search panel
                        if line.hide_search_panel:
                            for node in arch.xpath('//searchpanel'):
                                node.getparent().remove(node)
                                modified = True

            if modified:
                view_data['arch'] = etree.tostring(arch, encoding='unicode')

        return result

    # ─────────────────────────────────────────────────────────────────────────
    # _search — domain rules (hard mode)
    # ─────────────────────────────────────────────────────────────────────────
    @api.model
    def _tbip_domain_rule_leaves(self):
        """
        Return the extra domain leaves the tbip Domain Access rules impose on
        this model for the current user (a fresh list; may be empty).

        Applied to every search of a non-superuser uid, including searches
        made with sudo() (sudo() keeps the uid), as in the original module.
        Only uid 1 (OdooBot / __system__) is exempt. The rule data is cached
        per transaction, so applying it to many nested searches stays cheap.
        """
        env = self.env
        if env.uid == SUPERUSER_ID:
            return []
        if getattr(_tbip_search_guard, 'active', False):
            return []
        if not _tbip_table_exists(env.cr, 'tbip_access_rule'):
            return []

        cache = _tbip_tx_cache(env.cr)
        previous = getattr(_tbip_search_guard, 'active', False)
        _tbip_search_guard.active = True
        try:
            _found, company_id, _groups, rule_ids = _tbip_user_context(env)
            if not rule_ids:
                return []
            model_name = self._name
            key = ('leaves', env.uid, company_id, rule_ids, model_name)
            if key not in cache:
                exprs = _tbip_domain_expressions(env, rule_ids).get(
                    model_name, [])
                leaves = []
                for expr in exprs:
                    # Both hard and soft modes filter via _search.
                    # Hard = true security rule (cannot be bypassed).
                    # Soft = view-level filter (same _search effect,
                    #        but communicated as "view only" to admin).
                    try:
                        parsed = safe_eval(
                            expr, {'uid': env.uid, 'company_id': company_id}
                        )
                        if not isinstance(parsed, (list, tuple)):
                            raise ValueError(
                                'domain must be a list, got %r' % (parsed,))
                        leaves += list(parsed)
                    except Exception as e:
                        # Logged once per transaction instead of once per
                        # (nested) search.
                        _logger.warning(
                            'tbip domain rule error on %s (%r): %s',
                            model_name, expr, e
                        )
                cache[key] = tuple(leaves)
            return list(cache[key])
        finally:
            _tbip_search_guard.active = previous

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None):
        # Rule leaves are resolved *before* query construction starts; no SQL
        # from this module runs once super()._search() is building the query.
        extra_domain = self._tbip_domain_rule_leaves()
        if extra_domain:
            domain = list(domain) + extra_domain
        return super()._search(domain, offset=offset, limit=limit, order=order)

    # ─────────────────────────────────────────────────────────────────────────
    # check_access_rights — model-level CRUD rules + read-only user
    # NOTE: deprecated in Odoo 18 (the ORM calls check_access/_check_access);
    # behaviour kept unchanged, only the cursor handling was aligned.
    # ─────────────────────────────────────────────────────────────────────────
    def check_access_rights(self, operation, raise_exception=True):
        uid = self.env.uid
        _SKIP = {
            'tbip.access.rule', 'tbip.access.rule.menu',
            'tbip.access.rule.model', 'tbip.access.rule.field',
            'tbip.access.rule.domain', 'tbip.access.rule.button',
            'tbip.access.rule.tab', 'tbip.access.rule.filter',
            'res.users', 'res.groups', 'res.company',
        }
        if uid != 1 and self._name not in _SKIP:
            if (not getattr(_tbip_access_guard, 'active', False)
                    and _tbip_table_exists(self.env.cr, 'tbip_access_rule')):
                previous = getattr(_tbip_access_guard, 'active', False)
                _tbip_access_guard.active = True
                try:
                    # Some models proxy through a parent model for rules.
                    # e.g. product.product create goes through product.template
                    _MODEL_ALIAS = {
                        'product.product': 'product.template',
                    }
                    model_name = _MODEL_ALIAS.get(self._name, self._name)

                    _found, _company_id, _groups, rule_ids = \
                        _tbip_user_context(self.env)

                    if rule_ids:
                        rules = self.env['tbip.access.rule'].sudo().browse(
                            rule_ids
                        )
                        op_map = {
                            'create': 'allow_create',
                            'read': 'allow_read',
                            'write': 'allow_write',
                            'unlink': 'allow_unlink',
                        }
                        allow_field = op_map.get(operation)
                        if allow_field:
                            for rule in rules:
                                for line in rule.model_line_ids.filtered(
                                        lambda l:
                                        l.model_id.model == model_name):
                                    if not getattr(line, allow_field):
                                        if raise_exception:
                                            from odoo.exceptions import (
                                                AccessError
                                            )
                                            raise AccessError(
                                                f"Access blocked by Access "
                                                f"Management rule on "
                                                f"'{model_name}'."
                                            )
                                        return False

                        is_readonly = any(r.read_only for r in rules)
                        if (is_readonly
                                and operation in ('create', 'write', 'unlink')):
                            if raise_exception:
                                from odoo.exceptions import AccessError
                                raise AccessError(
                                    "You are a Read-Only user and cannot "
                                    "perform write operations."
                                )
                            return False
                finally:
                    _tbip_access_guard.active = previous

        return super().check_access_rights(
            operation, raise_exception=raise_exception
        )