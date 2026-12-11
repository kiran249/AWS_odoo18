# -*- coding: utf-8 -*-
"""Expenditure Budget Report - read-only report engine.

Flow (fully batched, no per-account search):
    1. search approved budget.statement of the
       "Generation of State Budget Statement" menu ONLY             (1 query)
    2. _read_group the statement lines (revenue, expenditure and the
       Additional Details tab) by account, statement and every analytic
       segment                                              (1 query per model)
         -> ``facts``: {(account, organisation, dimensions): [fy, fy+1, fy+2]}
       Organisation = statement Segment 1 (line Segment 1 = sub-Organisation),
       amounts = fy_approved / fy_plus_1_approved / fy_plus_2_approved.
    3. own amounts per account are summed from the facts -> drill-down
       always reconciles with the consolidated figures. Only accounts with a
       non-zero approved amount are kept (accounts used in the budget).
    4. load used accounts + all their ancestors, level by level
    5. presentation, driven by the wizard View Type:
         * Account / Economic Segment
             - account hierarchy tree (expand / Unfold All / Fold All)
             - leaf accounts are the last row
               (no segment drill-down, no Organisation)
         * Organisation
             - matrix: Organisation -> child Organisations as rows, the
               accounts of the selected Economic Sector Level (coa_level)
               used in the budget as columns, each split into
               FY / FY+1 / FY+2

Nothing is ever written: the report is a pure read of live data.
"""
import io
import logging
import re
from collections import defaultdict

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.osv import expression
from odoo.tools.misc import formatLang
from odoo.tools.safe_eval import safe_eval

try:
    import xlsxwriter
except ImportError:  # pragma: no cover
    xlsxwriter = None

_logger = logging.getLogger(__name__)

AMOUNT_KEYS = ("current_year_amount", "plus_1_amount", "plus_2_amount")

VIEW_ACCOUNT = "account"
VIEW_ORGANISATION = "organisation"

NO_ORGANISATION = 0

# Organisation view: default Economic Sector Level of the account columns
# (account.account.coa_level of tbip_account_parent, root = 1)
DEFAULT_COA_LEVEL = 2


def _zero():
    return [0.0, 0.0, 0.0]


def _add(bucket, amounts):
    for i in range(3):
        bucket[i] += amounts[i]


class ExpenditureBudgetReport(models.AbstractModel):
    _name = "tbip.expenditure.budget.report"
    _description = "Expenditure Budget Report Engine"

    _REPORT_GROUPS = (
        "account.group_account_readonly",
        "account.group_account_user",
    )

    # ------------------------------------------------------------------
    # Data source: APPROVED budget.statement (tbip_budget_control)
    # ------------------------------------------------------------------
    # Report source = ONLY the "Generation of State Budget Statement" menu
    # (Consolidation and Approval). The other Statement menus (T1/T2,
    # EBF, Capital, Recurrent/Overall consolidations) are NOT read.
    _SOURCE_ACTION = "tbip_budget_control.action_budget_statement_state_budget_statement"

    # Kept for reference / API compatibility only (not used as data source)
    _STATEMENT_ACTIONS = {
        "recurrent": (
            "tbip_budget_control.action_budget_statement_recurrent_tier2",
            "tbip_budget_control.action_budget_statement_recurrent_tier1",
            "tbip_budget_control.action_budget_statement_recurrent_consolidated",
            "tbip_budget_control.action_budget_statement_state_recurrent",
        ),
        "ebf": ("tbip_budget_control.action_budget_statement_ebf",),
        "capital": (
            "tbip_budget_control.action_budget_statement_capital_tier1",
            "tbip_budget_control.action_budget_statement_state_capital",
        ),
        "consolidation": (
            "tbip_budget_control.action_budget_statement_overall_consolidated",
            "tbip_budget_control.action_budget_statement_state_budget_statement",
        ),
    }
    # Budget Type (hidden filter, kept for API compatibility)
    _BUDGET_TYPE_ACTIONS = {
        "recurrent": _STATEMENT_ACTIONS["recurrent"] + _STATEMENT_ACTIONS["ebf"],
        "capital": _STATEMENT_ACTIONS["capital"],
    }
    # Statement line models: one line per account + segments, amounts stored
    #   * budget.statement.revenue.line      -> Revenue / EBF Revenue tabs
    #   * budget.statement.expenditure.line  -> Recurrent / Capital /
    #                                           EBF Expenditure tabs
    _STATEMENT_LINE_MODELS = (
        "budget.statement.revenue.line",
        "budget.statement.expenditure.line",
    )
    # Additional Details tab: its line model(s). Fill in the model name shown
    # in Developer mode (tab list -> "Relation"), e.g.
    #   _ADDITIONAL_LINE_MODELS = ("budget.statement.additional.line",)
    # A model is used only if it is installed and has statement_id,
    # account_id and the amount fields (see _get_line_amount_fields).
    # Authorization Documents, Approval History and General Statement are
    # NOT read (General Statement is a summary -> would count twice).
    _ADDITIONAL_LINE_MODELS = ()
    # Amount fields per line model when they differ from _STATEMENT_AMOUNTS:
    #   {"budget.statement.additional.line": ("fy_amount", "fy1_amount", "fy2_amount")}
    _LINE_AMOUNT_FIELDS = {}
    # budget.base.line amount -> report year position (FY, FY+1, FY+2)
    _STATEMENT_AMOUNTS = ("fy_approved", "fy_plus_1_approved", "fy_plus_2_approved")
    _REPORT_CEILING_TYPES = {
        "budget.statement.expenditure.line": (
            "recurrent_expenditure", "centrally_managed_expenses",
            "technical_expenditure", "capital_expenditure",
        ),
    }

    # ------------------------------------------------------------------
    # Line models read by the report
    # ------------------------------------------------------------------
    @api.model
    def _get_line_amount_fields(self, model_name):
        return self._LINE_AMOUNT_FIELDS.get(model_name) or self._STATEMENT_AMOUNTS

    @api.model
    def _get_statement_line_models(self):
        """Every line model of the report tabs: Revenue / EBF Revenue,
        Recurrent / Capital / EBF Expenditure and Additional Details.
        A model that is missing or lacks statement_id / account_id / the
        amount fields is skipped (logged), so a wrong name never breaks
        the report."""
        result = []
        for name in self._STATEMENT_LINE_MODELS + tuple(self._ADDITIONAL_LINE_MODELS):
            if name in result or name not in self.env:
                continue
            if name not in self._REPORT_CEILING_TYPES:
                continue
            fields_ = self.env[name]._fields
            needed = ("statement_id", "account_id") + tuple(self._get_line_amount_fields(name))
            missing = [f for f in needed if f not in fields_ or not fields_[f].store]
            if missing:
                _logger.warning(
                    "Expenditure Budget Report: line model %s skipped, missing stored "
                    "field(s) %s", name, ", ".join(missing),
                )
                continue
            result.append(name)
        return result

    # Drill-down dimensions below the Organisation (budget.statement.segment1):
    # the analytic segments of the statement lines. segment1 on a line is the
    # line's (sub-)Organisation.
    _DIMENSION_SEGMENTS = tuple(f"segment{i}" for i in range(1, 11))

    # ------------------------------------------------------------------
    # Selections used by the wizard
    # ------------------------------------------------------------------
    @api.model
    def _get_budget_type_selection(self):
        return [
            ("recurrent", _("Recurrent Expenditure")),
            ("capital", _("Capital Expenditure")),
        ]

    @api.model
    def _get_budget_type_report_label(self, budget_type):
        return {
            "recurrent": _("Recurrent Expenditure Budget"),
            "capital": _("Capital Expenditure Budget"),
        }.get(budget_type, _("All Budget Types"))

    @api.model
    def _check_coa_level(self, company, level):
        """Raise when no account of the company chart has this coa_level."""
        if not level or level < 1:
            raise UserError(_("Please enter an Economic Sector Level (1, 2, 3, ...)."))
        Account = self.env["account.account"]
        if "coa_level" not in Account._fields:
            return True
        # sudo + show_parent_account: 'view' chapters must be counted too
        exists = Account.sudo().with_context(
            show_parent_account=True, active_test=False
        ).search_count(
            [("coa_level", "=", level), ("company_ids", "in", company.id)], limit=1
        )
        if not exists:
            raise UserError(_(
                "There is no Economic Sector with level %(level)s in the Chart of "
                "Accounts of %(company)s. Please enter an existing level.",
                level=level, company=company.display_name,
            ))
        return True

    @api.model
    def _get_view_type_selection(self):
        return [
            (VIEW_ACCOUNT, _("Account / Economic Segment")),
            (VIEW_ORGANISATION, _("Organisation")),
        ]

    # ------------------------------------------------------------------
    # Options / security
    # ------------------------------------------------------------------
    @api.model
    def _check_report_access(self):
        if not any(self.env.user.has_group(g) for g in self._REPORT_GROUPS):
            raise AccessError(_("You are not allowed to view the Expenditure Budget Report."))

    @api.model
    def _prepare_options(self, options):
        """Validate raw JSON options and convert them to records."""
        self._check_report_access()
        options = options or {}

        def _id(key):
            try:
                return int(options.get(key) or 0)
            except (TypeError, ValueError):
                return 0

        company = self.env["res.company"].browse(_id("company_id")).exists()
        if not company or company.id not in self.env.user.company_ids.ids:
            raise UserError(_("Please select a Company you have access to."))

        fiscal_year = self.env["account.fiscal.year"].browse(_id("fiscal_year_id")).exists()
        if not fiscal_year:
            raise UserError(_("Please select a Budget Year."))

        account = (
            self.env["account.account"]
            .with_context(show_parent_account=True, active_test=False)
            .browse(_id("account_id"))
            .exists()
        )
        organisation = self.env["account.analytic.account"].browse(_id("organisation_id")).exists()

        start_year = False
        if fiscal_year.date_from:
            start_year = fiscal_year.date_from.year
        elif fiscal_year.date_to:
            start_year = fiscal_year.date_to.year
        else:
            try:
                start_year = int(fiscal_year.name)
            except (TypeError, ValueError):
                start_year = False

        view_type = (
            VIEW_ORGANISATION if options.get("view_type") == VIEW_ORGANISATION else VIEW_ACCOUNT
        )
        if view_type != VIEW_ORGANISATION:
            # the Organisation filter belongs to the Organisation view only
            organisation = self.env["account.analytic.account"]

        ceiling_ids = []
        for value in options.get("ceiling_type_ids") or []:
            try:
                ceiling_ids.append(int(value))
            except (TypeError, ValueError):
                continue
        # only expenditure Ceiling Types; empty = all of them
        ceiling_types = self.env["budget.ceiling.type"].browse(ceiling_ids).exists().filtered(
            lambda ceiling: ceiling.type in self._EXPENDITURE_TYPES
        )

        return {
            "ceiling_types": ceiling_types,
            "company": company,
            "fiscal_year": fiscal_year,
            "account": account,
            "organisation": organisation,
            "start_year": start_year,
            # unknown / empty value -> all Budget Types
            "budget_type": (
                options.get("budget_type")
                if options.get("budget_type") in self._BUDGET_TYPE_ACTIONS else False
            ),
            "view_type": view_type,
            # Economic Sector Level = COA level of the Organisation view columns
            "coa_level": max(_id("coa_level") or DEFAULT_COA_LEVEL, 1),
        }

    @api.model
    def _year_labels(self, start_year):
        if not start_year:
            return [_("FY"), _("FY+1"), _("FY+2")]
        return [str(start_year), str(start_year + 1), str(start_year + 2)]

    # ------------------------------------------------------------------
    # Data collection
    # ------------------------------------------------------------------
    @api.model
    def _eval_action_domain(self, action):
        """Evaluated domain of a window action (FALSE if it cannot be read)."""
        eval_ctx = {
            "uid": self.env.uid,
            "user": self.env.user,
            "context": dict(self.env.context),
            "company_id": self.env.company.id,
            "company_ids": self.env.companies.ids,
            "allowed_company_ids": self.env.companies.ids,
        }
        try:
            return list(safe_eval(action.domain or "[]", eval_ctx))
        except Exception:  # noqa: BLE001 - a broken menu domain must not break the report
            _logger.warning("Expenditure Budget Report: cannot evaluate domain of %s", action)
            return expression.FALSE_DOMAIN

    @api.model
    def _get_source_action(self):
        """Window action of the 'Generation of State Budget Statement' menu."""
        action = self.env.ref(self._SOURCE_ACTION, raise_if_not_found=False)
        if action and action._name == "ir.actions.act_window" \
                and action.res_model == "budget.statement":
            return action.sudo()
        _logger.warning(
            "Expenditure Budget Report: source action %s not found", self._SOURCE_ACTION
        )
        return self.env["ir.actions.act_window"]

    @api.model
    def _get_action_context_domain(self, action):
        """Fallback when the action has no domain: build one from its
        ``default_<field>`` context keys (how the menu tags its records)."""
        try:
            ctx = safe_eval(action.context or "{}", {
                "uid": self.env.uid,
                "context": dict(self.env.context),
                "active_id": False,
                "allowed_company_ids": self.env.companies.ids,
            })
        except Exception:  # noqa: BLE001
            return []
        Statement = self.env["budget.statement"]
        domain = []
        for key, value in (ctx or {}).items():
            fname = key[len("default_"):] if key.startswith("default_") else False
            field = Statement._fields.get(fname) if fname else None
            if field and field.store and field.type in (
                "selection", "boolean", "char", "many2one", "integer"
            ):
                domain.append((fname, "=", value))
        return domain

    @api.model
    def _get_statement_domain(self, budget_type=False):
        """Domain of the 'Generation of State Budget Statement' menu ONLY.
        ``budget_type`` is ignored: the source is always the State Budget
        Statement."""
        action = self._get_source_action()
        if not action:
            return expression.FALSE_DOMAIN
        domain = self._eval_action_domain(action)
        if not domain:
            domain = self._get_action_context_domain(action)
        if not domain:
            # never fall back to ALL statements
            _logger.warning(
                "Expenditure Budget Report: %s has no domain / default context; "
                "cannot isolate State Budget Statements", self._SOURCE_ACTION
            )
            return expression.FALSE_DOMAIN
        return domain

    @api.model
    def _get_analytic_parent_field(self):
        """Name of the self-referencing parent Many2one on
        account.analytic.account ('parent_id' preferred), or False."""
        Analytic = self.env["account.analytic.account"]
        candidates = ["parent_id"] + [
            name for name, f in Analytic._fields.items()
            if f.type == "many2one" and f.comodel_name == Analytic._name
            and f.store and name != "parent_id"
        ]
        for name in candidates:
            f = Analytic._fields.get(name)
            if f and f.type == "many2one" and f.comodel_name == Analytic._name:
                return name
        return False

    @api.model
    def _get_organisation_family_ids(self, organisation):
        """Selected Organisation + all its descendants (any depth),
        one query per hierarchy level; protected against cycles."""
        family = set(organisation.ids)
        parent_field = self._get_analytic_parent_field()
        if not parent_field:
            return list(family)
        Analytic = self.env["account.analytic.account"].with_context(active_test=False)
        to_expand = set(family)
        while to_expand:
            children = Analytic.search([(parent_field, "in", list(to_expand))])
            to_expand = set(children.ids) - family
            family |= to_expand
        return list(family)

    @api.model
    def _active_domain(self, model_name):
        """[("active", "=", True)] when the model has an ``active`` field.
        Explicit, so archived records stay out even when the context
        carries active_test=False."""
        if "active" in self.env[model_name]._fields:
            return [("active", "=", True)]
        return []

    @api.model
    def _get_approved_statements(self, opts):
        # every state (draft, in progress, approved, ...) is reported,
        # active records only
        domain = self._get_statement_domain(opts["budget_type"]) + [
            ("fiscal_year_id", "=", opts["fiscal_year"].id),
            ("company_id", "in", [opts["company"].id, False]),
        ] + self._active_domain("budget.statement")
        # plain search -> ACLs and record rules of the current user apply
        return self.env["budget.statement"].search(domain)

    @api.model
    def _get_dimension_fields(self):
        """Drill-down dimensions: [(path, field, comodel)].

        The analytic segments (segment1 .. segment10) present on the
        revenue + expenditure line models, labelled with their Analytic Plan.
        (Additional Details lines use the segments they have; a missing
        segment counts as empty.)
        """
        models = [self.env[m] for m in self._STATEMENT_LINE_MODELS if m in self.env]
        return [
            ("line", name, models[0]._fields[name].comodel_name)
            for name in self._DIMENSION_SEGMENTS
            if models and all(name in m._fields and m._fields[name].store for m in models)
        ]

    
    _LINE_MODEL = "budget.statement.expenditure.line"
    # expenditure ceiling types (budget.ceiling.type.type)
    _EXPENDITURE_TYPES = (
        "recurrent_expenditure",
        "centrally_managed_expenses",
        "technical_expenditure",
        "capital_expenditure",
    )

    @api.model
    def _get_line_domains(self, opts):
        """[(line model, extra domain)] - the expenditure lines of the
        selected Ceiling Types (empty = all expenditure types).
        The Organisation filter is applied here, on the line Segment 1."""
        if opts["ceiling_types"]:
            domain = [("budget_ceiling_type_id", "in", opts["ceiling_types"].ids)]
        else:
            domain = [("budget_ceiling_type_id.type", "in", list(self._EXPENDITURE_TYPES))]
        if opts["organisation"]:
            family = self._get_organisation_family_ids(opts["organisation"])
            domain.append(("segment1", "in", family))
        return [(self._LINE_MODEL, domain)]
    
    @api.model
    def _get_facts(self, opts, statements, dim_fields):
        """{(account_id, organisation_id, dims): [fy, fy+1, fy+2]}.

        One _read_group per statement line model (revenue, expenditure and
        Additional Details).
        Every line lands in exactly one fact, so the facts are the single
        source for tree, organisation and drill-down figures.
        Organisation = the statement's Segment 1; a line Segment 1 that
        differs from it is kept as the line's sub-Organisation.
        """
        facts = defaultdict(_zero)
        if not statements:
            return facts
        header_org = {st.id: st.segment1.id for st in statements}
        dim_names = [name for _p, name, _c in dim_fields]
        valid_models = self._get_statement_line_models()
        for model, line_domain in self._get_line_domains(opts):
            if model not in valid_models:
                continue
            Line = self.env[model].with_context(show_parent_account=True)
            aggregates = [f"{f}:sum" for f in self._get_line_amount_fields(model)]
            # only the segments this model really has (Additional Details
            # lines may have fewer); the others count as empty
            line_dims = [n for n in dim_names if n in Line._fields and Line._fields[n].store]
            groupby = ["account_id", "statement_id"] + line_dims
            n_group = len(groupby)
            domain = [
                ("statement_id", "in", statements.ids),
                ("account_id", "!=", False),
                ("budget_ceiling_type_id.type", "in",
                 list(self._REPORT_CEILING_TYPES.get(model, ()))),
            ] + self._active_domain(model)
            if opts["organisation"]:
                domain.append(("segment1", "in",
                               self._get_organisation_family_ids(opts["organisation"])))
            for row in Line._read_group(domain, groupby, aggregates):
                account, statement = row[0], row[1]
                seg = {n: rec.id for n, rec in zip(line_dims, row[2:n_group])}
                org_id = header_org.get(statement.id) or seg.get("segment1") or NO_ORGANISATION
                if seg.get("segment1") == org_id:
                    seg["segment1"] = False  # same as the header -> no sub-Organisation
                dims = tuple(seg.get(n) or False for n in dim_names)
                amounts = [row[n_group + i] or 0.0 for i in range(3)]
                if any(amounts):
                    _add(facts[(account.id, org_id, dims)], amounts)
        return facts

    @api.model
    def _get_own_amounts(self, opts, statements):
        """{account_id: [fy, fy+1, fy+2]} - kept for backward compatibility."""
        return self._own_from_facts(
            self._get_facts(opts, statements, self._get_dimension_fields())
        )

    @api.model
    def _own_from_facts(self, facts):
        own = defaultdict(_zero)
        for (account_id, _org, _dims), amounts in facts.items():
            _add(own[account_id], amounts)
        # only accounts with a real budget amount (FY / FY+1 / FY+2 not all 0)
        return {acc: amts for acc, amts in own.items() if any(amts)}

    @api.model
    def _load_account_nodes(self, opts, account_ids):
        """Used accounts + every ancestor, one query per hierarchy depth."""
        Account = (
            self.env["account.account"]
            .with_company(opts["company"])
            .with_context(show_parent_account=True, active_test=False)
        )
        read_fields = ["code", "name", "account_type", "parent_id"]
        has_level = "coa_level" in Account._fields
        if has_level:
            read_fields.append("coa_level")
        type_labels = dict(Account._fields["account_type"]._description_selection(self.env))
        nodes = {}
        to_fetch = set(account_ids)
        while to_fetch:
            # search_fetch loads only the listed fields; parent_id is read as
            # an id (no parent display_name -> no full-row prefetch)
            for acc in Account.search_fetch([("id", "in", list(to_fetch))], read_fields):
                nodes[acc.id] = {
                    "id": acc.id,
                    "code": acc.code or "",
                    "name": acc.name or "",
                    "account_type": acc.account_type,
                    "account_type_label": type_labels.get(acc.account_type, ""),
                    "parent_id": acc.parent_id.id or False,
                    "coa_level": (acc.coa_level or 0) if has_level else 0,
                }
            # stop at already-known ids -> also protects against parent cycles
            next_ids = {n["parent_id"] for n in nodes.values() if n["parent_id"]}
            to_fetch = next_ids - set(nodes) - to_fetch
        return nodes

    @api.model
    def _get_chart_account_ids(self, opts, exact=False):
        """Accounts of the company's Economic Segment chart with coa_level
        1 .. selected level (or exactly the selected level when ``exact``).

        NOT used by the report any more (it shows only the accounts used in
        the budget); kept for API compatibility / a future "all accounts"
        option.

        Only accounts that really belong to the chart hierarchy are kept:
        the top ancestor must be a 'view' (chapter) account, e.g. 60000000
        Expenses. Stand-alone accounts without a parent (Odoo's default
        1000 Cash, 6100 Salary Expenses, 9000000 Interim ... accounts) get
        coa_level = 1 from tbip_account_parent but are NOT part of the
        Economic Segment chart, so they are left out. Archived / deprecated
        accounts are left out too.
        """
        Account = (
            self.env["account.account"]
            .with_company(opts["company"])
            .with_context(show_parent_account=True)
        )
        if "coa_level" not in Account._fields:
            return []
        level = opts["coa_level"]
        domain = [
            ("coa_level", "=", level) if exact else ("coa_level", "<=", level),
            ("coa_level", ">", 0),
            ("company_ids", "in", opts["company"].id),
        ]
        if "deprecated" in Account._fields:
            domain.append(("deprecated", "=", False))
        try:
            ids = Account.search(domain).ids
            nodes = self._load_account_nodes(opts, ids) if ids else {}
        except AccessError:
            return []  # only the accounts with data
        result = []
        for acc_id in ids:
            chain = self._ancestor_chain(nodes, acc_id)
            if chain and nodes[chain[-1]]["account_type"] == "view":
                result.append(acc_id)
        return result

    @api.model
    def _rollup(self, nodes, own):
        """aggregated = own + all descendants.

        Every own amount is pushed up its ancestor chain exactly once, so a
        parent never re-adds a child's already-aggregated total.
        """
        aggregated = {nid: _zero() for nid in nodes}
        for acc_id, amounts in own.items():
            current, seen = acc_id, set()
            while current and current in nodes and current not in seen:
                seen.add(current)
                _add(aggregated[current], amounts)
                current = nodes[current]["parent_id"]
        return aggregated

    @api.model
    def _ancestor_chain(self, nodes, account_id):
        """[account, parent, ..., root] restricted to loaded nodes."""
        chain, current = [], account_id
        while current and current in nodes and current not in chain:
            chain.append(current)
            current = nodes[current]["parent_id"]
        return chain

    @api.model
    def _organisation_names(self, facts):
        ids = {org for (_a, org, _d) in facts if org}
        records = self.env["account.analytic.account"].browse(list(ids)).exists()
        names = {rec.id: rec.display_name for rec in records}
        names[NO_ORGANISATION] = _("Without Organisation")
        return names

    @api.model
    def _get_segment_label(self, path, fname):
        """Analytic Plan configured for the segment (plan.segments), else the
        field label. L2 segment1 = the line's sub-Organisation."""
        if fname == "segment1":
            return _("Sub-Organisation")
        Plan = self.env["account.analytic.plan"]
        if "segments" in Plan._fields:
            plan = Plan.search([("segments", "=", fname)], limit=1)
            if plan:
                return plan.display_name
        return self.env[self._STATEMENT_LINE_MODELS[0]].fields_get(
            [fname], ["string"])[fname]["string"]

    @api.model
    def _dimension_names(self, dim_fields, facts):
        """{(dim index, record id): 'Label: Value'}.

        Analytic values are labelled with their Analytic Plan (e.g. "Source
        of Funding"), other values with the field's own label.
        """
        ids_by_index = defaultdict(set)
        for (_a, _o, dims) in facts:
            for i, rid in enumerate(dims):
                if rid:
                    ids_by_index[i].add(rid)
        names = {}
        for i, (path, fname, comodel) in enumerate(dim_fields):
            ids = ids_by_index.get(i)
            if not ids:
                continue
            field_label = self._get_segment_label(path, fname)
            try:
                records = self.env[comodel].with_context(active_test=False).browse(list(ids)).exists()
                for rec in records:
                    names[(i, rec.id)] = f"{field_label}: {rec.display_name}"
            except AccessError:
                for rid in ids:
                    names[(i, rid)] = f"{field_label}: #{rid}"
        return names

    @api.model
    def _compute_tree(self, options):
        """Core computation shared by every public method."""
        opts = self._prepare_options(options)
        statements = self._get_approved_statements(opts)
        dim_fields = self._get_dimension_fields()
        facts = self._get_facts(opts, statements, dim_fields)
        own = self._own_from_facts(facts)
        # ONLY the accounts used in the approved budget (+ their ancestors,
        # loaded below) - accounts without budget data are not shown
        account_ids = set(own)
        nodes = self._load_account_nodes(opts, account_ids) if account_ids else {}

        aggregated = self._rollup(nodes, own)

        children = defaultdict(list)
        for nid, node in nodes.items():
            if node["parent_id"] in nodes:
                children[node["parent_id"]].append(nid)
        sort_key = lambda nid: (nodes[nid]["code"], nodes[nid]["name"], nid)
        for kids in children.values():
            kids.sort(key=sort_key)

        if opts["account"]:
            # selected account becomes the only root -> its subtree only
            roots = [opts["account"].id] if opts["account"].id in nodes else []
        else:
            roots = sorted(
                (nid for nid, n in nodes.items() if n["parent_id"] not in nodes),
                key=sort_key,
            )

        return {
            "opts": opts,
            "statements": statements,
            "nodes": nodes,
            "own": own,
            "aggregated": aggregated,
            "facts": facts,
            "dim_fields": dim_fields,
            "organisation_names": self._organisation_names(facts),
            "dimension_names": self._dimension_names(dim_fields, facts),
            "children": children,
            "roots": roots,
            "sort_key": sort_key,
        }

    @api.model
    def _get_buckets(self, tree):
        """{account_id: top account} - every account with data mapped ONCE to
        its root account (or to the selected Account). Accounts outside the
        selected Account's subtree are left out."""
        nodes = tree["nodes"]
        stop = tree["opts"]["account"].id if tree["opts"]["account"] else False
        mapping = {}
        for acc_id in tree["own"]:
            chain = self._ancestor_chain(nodes, acc_id)
            if not chain:
                continue
            if stop:
                if stop not in chain:
                    continue
                chain = chain[: chain.index(stop) + 1]
            mapping[acc_id] = chain[-1]
        return mapping

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    @api.model
    def _with_amounts(self, vals, amounts):
        for i, key in enumerate(AMOUNT_KEYS):
            vals[key] = amounts[i]
        return vals

    @api.model
    def _account_level(self, tree, nid):
        """COA level of an account of the loaded tree (stored coa_level of
        tbip_account_parent, else its depth; root = 1)."""
        chain = self._ancestor_chain(tree["nodes"], nid)
        return self._node_coa_level(tree["nodes"], chain, nid) if chain else 1

    @api.model
    def _line_dict(self, tree, nid, level):
        """Hierarchical account line."""
        node = tree["nodes"][nid]
        own = tree["own"].get(nid, _zero())
        # Economic Sector Level: the tree stops at the selected COA level.
        # An account AT that level is the last row (its amount still includes
        # every descendant) and cannot be unfolded any further.
        capped = self._account_level(tree, nid) >= tree["opts"]["coa_level"]
        has_children = not capped and bool(tree["children"].get(nid))
        # Account view shows accounts only - no Source of Funding / Project
        # segment drill-down
        has_makeup = False
        vals = {
            "id": nid,
            "kind": "account",
            "account_id": nid,
            "parent_id": node["parent_id"] if level > 1 else False,
            "level": level,
            "code": node["code"],
            "name": node["name"],
            "account_type": node["account_type"],
            "account_type_label": node["account_type_label"],
            "is_view": node["account_type"] == "view",
            "unfoldable": has_children or has_makeup,
            "drill": "accounts" if has_children else ("makeup" if has_makeup else False),
            "makeup_key": nid,
        }
        self._with_amounts(vals, tree["aggregated"][nid])
        for i, key in enumerate(AMOUNT_KEYS):
            vals["own_" + key] = own[i]
        return vals

    @api.model
    def _lines_nested(self, tree, ids, level):
        result = []
        for nid in ids:
            line = self._line_dict(tree, nid, level)
            if line["drill"] == "makeup":
                line["lines"] = self._segment_lines(tree, nid, level + 1)
            elif line["drill"] == "accounts":
                line["lines"] = self._lines_nested(tree, tree["children"].get(nid, []), level + 1)
            else:
                line["lines"] = []
            result.append(line)
        return result

    @api.model
    def _dimension_label(self, tree, dims):
        names = tree["dimension_names"]
        parts = [names.get((i, rid)) for i, rid in enumerate(dims) if rid]
        return " · ".join(p for p in parts if p) or _("Not specified")

    @api.model
    def _account_view_dim_indexes(self, tree):
        """Dimension positions shown in the Account view: every segment except
        segment1 (Organisation / Sub-Organisation)."""
        return [
            i for i, (path, name, _c) in enumerate(tree["dim_fields"])
            if name != "segment1"
        ]

    @api.model
    def _account_segments(self, tree, account_id):
        """{dims: amounts} of one account, Organisation removed.

        Facts are summed over every Organisation and re-keyed on the non
        Organisation segments only, so the lines still reconcile with the
        account total. Returns {} when no segment is set at all (nothing to
        drill into).
        """
        cache = tree.setdefault("_segments_cache", {})
        if account_id in cache:
            return cache[account_id]
        keep = self._account_view_dim_indexes(tree)
        n_dims = len(tree["dim_fields"])
        segments = defaultdict(_zero)
        for (acc_id, _org, dims), amts in tree["facts"].items():
            if acc_id != account_id:
                continue
            key = tuple(dims[i] if i in keep else False for i in range(n_dims))
            _add(segments[key], amts)
        segments = {k: v for k, v in segments.items() if any(v)}
        if not any(any(k) for k in segments):
            segments = {}
        cache[account_id] = segments
        return segments

    @api.model
    def _segment_lines(self, tree, account_id, level):
        """Account view drill-down of a leaf account: one line per segment
        combination (Source of Funding / Project / ...), no Organisation."""
        items = sorted(
            self._account_segments(tree, account_id).items(),
            key=lambda item: (not any(item[0]), self._dimension_label(tree, item[0]).lower()),
        )
        return [
            self._with_amounts({
                "id": f"{account_id}/d{n}",
                "kind": "dim",
                "level": level,
                "code": "",
                "name": self._dimension_label(tree, dims),
                "unfoldable": False,
                "drill": False,
            }, amts)
            for n, (dims, amts) in enumerate(items)
        ]

    # ------------------------------------------------------------------
    # View Type = Organisation: matrix
    #   rows    = Organisation -> child Organisations (analytic hierarchy)
    #   columns = accounts of the selected level used in the budget, each
    #             split into FY / FY+1 / FY+2
    # ------------------------------------------------------------------
    @api.model
    def _load_org_nodes(self, org_ids, stop_id):
        """Used Organisations + their ancestors (analytic parent hierarchy),
        one query per depth. The selected Organisation filter is the top."""
        Analytic = self.env["account.analytic.account"].with_context(active_test=False)
        parent_field = self._get_analytic_parent_field()
        fnames = ["name"] + [f for f in ("code", parent_field) if f and f in Analytic._fields]
        nodes = {}
        to_fetch = {oid for oid in org_ids if oid}
        while to_fetch:
            for rec in Analytic.search_fetch([("id", "in", list(to_fetch))], fnames):
                parent = rec[parent_field].id if parent_field else False
                if stop_id and rec.id == stop_id:
                    parent = False
                nodes[rec.id] = {
                    "id": rec.id,
                    "code": (rec.code or "") if "code" in fnames else "",
                    "name": rec.name or "",
                    "parent_id": parent or False,
                }
            next_ids = {n["parent_id"] for n in nodes.values() if n["parent_id"]}
            to_fetch = next_ids - set(nodes) - to_fetch
        if NO_ORGANISATION in org_ids:
            nodes[NO_ORGANISATION] = {
                "id": NO_ORGANISATION, "code": "",
                "name": _("Without Organisation"), "parent_id": False,
            }
        return nodes

    @api.model
    def _node_coa_level(self, nodes, chain, acc_id):
        """COA level of an account: stored coa_level (tbip_account_parent),
        else its depth in the loaded hierarchy (root = 1)."""
        return nodes[acc_id].get("coa_level") or (len(chain) - chain.index(acc_id))

    @api.model
    def _get_org_columns(self, tree):
        """Account columns of the Organisation matrix.

        Columns = only the accounts of the selected Economic Sector Level
        (coa_level) that carry approved budget data (dynamic). Returns
            ([{"id", "code", "name"}, ...] in chart order,
             {account_id with data: column account id}).
        Each account with data is mapped ONCE to its ancestor at that level
        (or to itself when it is at that level) -> no double counting.
        A posting account ABOVE the selected level becomes its own column,
        so no approved amount is ever left out.
        """
        opts = tree["opts"]
        level = opts["coa_level"]
        nodes = tree["nodes"]
        stop = opts["account"].id if opts["account"] else False
        mapping = {}
        for acc_id in tree["own"]:
            chain = self._ancestor_chain(nodes, acc_id)
            if not chain or (stop and stop not in chain):
                continue
            column = next(
                (nid for nid in chain if self._node_coa_level(nodes, chain, nid) == level),
                None,
            )
            if not column and self._node_coa_level(nodes, chain, acc_id) < level:
                # posting account above the selected level (no descendant at
                # that level) -> own column, so its amount is never lost
                column = acc_id
            if column:
                mapping[acc_id] = column

        info = {
            c: {
                "id": c,
                "code": nodes[c]["code"],
                "name": nodes[c]["name"],
                "coa_level": self._node_coa_level(
                    nodes, self._ancestor_chain(nodes, c), c
                ),
            }
            for c in set(mapping.values())
        }
        # columns = only the accounts of the selected level that are used in
        # the approved budget (no empty chart columns)
        self._add_column_subtitles(opts, info)
        # header label = "<code> <name>", e.g. "22 Goods and Services"
        for col in info.values():
            col["label"] = " ".join(p for p in (col["code"], col["name"]) if p)
        # ascending COA level first, then account code (numeric-aware)
        columns = sorted(
            info.values(),
            key=lambda c: (
                c["coa_level"],
                [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", c["code"] or "")],
                c["name"],
                c["id"],
            ),
        )
        return columns, mapping

    @api.model
    def _add_column_subtitles(self, opts, info):
        """Accounts of one level can share a name (e.g. two "Cash" accounts
        under different parents). Those columns get their parent account's
        name as a subtitle so they can be told apart without the code."""
        counts = defaultdict(int)
        for col in info.values():
            counts[(col["name"] or "").strip().lower()] += 1
        dup_ids = [
            cid for cid, col in info.items()
            if counts[(col["name"] or "").strip().lower()] > 1
        ]
        for col in info.values():
            col["subtitle"] = ""
        if not dup_ids:
            return
        Account = (
            self.env["account.account"]
            .with_company(opts["company"])
            .with_context(show_parent_account=True, active_test=False)
        )
        try:
            records = Account.search_fetch([("id", "in", dup_ids)], ["parent_id"])
            parents = {rec.id: rec.parent_id.id for rec in records}
            names = {
                rec.id: rec.name or ""
                for rec in Account.search_fetch(
                    [("id", "in", [p for p in parents.values() if p])], ["name"]
                )
            }
        except AccessError:
            return
        for cid in dup_ids:
            info[cid]["subtitle"] = names.get(parents.get(cid), "")

    @api.model
    def _org_tree(self, tree):
        """Organisation hierarchy with per-column amounts, from the same facts.

        The Organisation of a line is its own L2 segment1 (a child_of the
        statement's segment1), so child Organisations appear under their
        parent. Each fact is counted once on its own Organisation and rolled
        up the Organisation chain -> parent = own lines + child Orgs.
        """
        columns, mapping = self._get_org_columns(tree)
        col_index = {col["id"]: i for i, col in enumerate(columns)}
        seg1_idx = next(
            (i for i, (path, name, _c) in enumerate(tree["dim_fields"])
             if name == "segment1"),
            None,
        )
        own_col = defaultdict(lambda: [_zero() for _i in columns])  # org -> [col] -> amounts
        for (acc_id, org_id, dims), amts in tree["facts"].items():
            col = mapping.get(acc_id)
            if col is None:
                continue
            line_org = org_id
            if seg1_idx is not None and dims[seg1_idx]:
                line_org = dims[seg1_idx]
            _add(own_col[line_org][col_index[col]], amts)

        stop = tree["opts"]["organisation"].id if tree["opts"]["organisation"] else False
        org_nodes = self._load_org_nodes(set(own_col), stop)

        # roll every Organisation's own column amounts up its ancestor chain
        col_agg = {oid: [_zero() for _i in columns] for oid in org_nodes}
        for org_id, cols in own_col.items():
            current, seen = org_id, set()
            while current is not None and current in org_nodes and current not in seen:
                seen.add(current)
                for i, amts in enumerate(cols):
                    _add(col_agg[current][i], amts)
                current = org_nodes[current]["parent_id"] or None
        agg = {oid: [sum(c[y] for c in cols) for y in range(3)] for oid, cols in col_agg.items()}

        sort_key = lambda oid: (oid == NO_ORGANISATION, org_nodes[oid]["code"], org_nodes[oid]["name"].lower(), oid)
        org_children = defaultdict(list)
        for oid, node in org_nodes.items():
            if node["parent_id"] in org_nodes:
                org_children[node["parent_id"]].append(oid)
        for kids in org_children.values():
            kids.sort(key=sort_key)
        roots = sorted(
            (oid for oid, n in org_nodes.items() if n["parent_id"] not in org_nodes),
            key=sort_key,
        )
        return {
            "nodes": org_nodes,
            "columns": columns,
            "col_agg": col_agg,
            "agg": agg,
            "children": org_children,
            "roots": roots,
        }

    @api.model
    def _org_line(self, ot, org_id, level):
        node = ot["nodes"][org_id]
        has_kids = bool(ot["children"].get(org_id))
        vals = self._with_amounts({
            "id": f"o{org_id}",
            "kind": "organisation",
            "org_id": org_id,
            "account_id": False,
            "level": level,
            "code": node["code"],
            "name": node["name"],
            "is_view": False,
            "unfoldable": has_kids,
            "drill": "org" if has_kids else False,
        }, ot["agg"].get(org_id, _zero()))
        # one [fy, fy+1, fy+2] per account column, same order as ot["columns"]
        vals["col_amounts"] = ot["col_agg"].get(org_id) or [_zero() for _c in ot["columns"]]
        return vals

    @api.model
    def _org_children_lines(self, tree, ot, org_id, account_id, level, nested=False):
        """Child Organisation rows of one Organisation row.
        ``account_id`` is kept for API compatibility (accounts are columns)."""
        lines = [self._org_line(ot, child, level) for child in ot["children"].get(org_id, [])]
        if nested:
            for line in lines:
                if line["unfoldable"]:
                    line["lines"] = self._org_children_lines(
                        tree, ot, line["org_id"], False, level + 1, nested=True
                    )
        return lines

    # Public API (called from OWL through the ORM service)
    # ------------------------------------------------------------------
    @api.model
    def _report_context(self, opts):
        company = opts["company"]
        return {
            "title": _("Expenditure Budget Report"),
            "budget_year": opts["fiscal_year"].display_name,
            "account": (
                opts["account"].with_context(show_parent_account=True).display_name
                if opts["account"] else _("All Accounts")
            ),
            "organisation": (
                opts["organisation"].display_name
                if opts["organisation"] else _("All Organisations")
            ),
            "company": company.display_name,
            "ceiling_types_label": (
                ", ".join(opts["ceiling_types"].mapped("name"))
                if opts["ceiling_types"] else _("All Expenditure Types")
            ),
            "budget_type": self._get_budget_type_report_label(opts["budget_type"]),
            "view_type": opts["view_type"],
            "view_type_label": dict(self._get_view_type_selection())[opts["view_type"]],
            "coa_level_label": _("Level %s", opts["coa_level"]),
            "currency_id": company.currency_id.id,
            "currency_name": company.currency_id.name,
            "year_labels": self._year_labels(opts["start_year"]),
        }

    @api.model
    def get_report_context(self, options):
        return self._report_context(self._prepare_options(options))

    @api.model
    def get_lines(self, options, parent_id=False, level=1):
        """Lines of one level: roots when parent_id is False, else its children."""
        tree = self._compute_tree(options)
        if parent_id and (
            parent_id not in tree["nodes"]
            or self._account_level(tree, parent_id) >= tree["opts"]["coa_level"]
        ):
            return []  # never below the selected Economic Sector Level
        ids = tree["children"].get(parent_id, []) if parent_id else tree["roots"]
        return [self._line_dict(tree, nid, level) for nid in ids]

    @api.model
    def get_children(self, options, account_id, level=2):
        return self.get_lines(options, parent_id=int(account_id), level=level)

    @api.model
    def get_makeup(self, options, key, level=2):
        """Segment makeup is disabled in the Account view."""
        return []

    @api.model
    def get_org_lines(self, options, org_id, account_id=False, level=2):
        """Organisation view drill-down (lazy)."""
        tree = self._compute_tree(options)
        ot = self._org_tree(tree)
        return self._org_children_lines(
            tree, ot, int(org_id), int(account_id) if account_id else False, level
        )

    @api.model
    def get_all_lines(self, options):
        """Whole (already filtered) tree in one round trip - used by Unfold All."""
        return self._all_lines(self._compute_tree(options))

    @api.model
    def _all_lines(self, tree):
        if tree["opts"]["view_type"] == VIEW_ORGANISATION:
            ot = self._org_tree(tree)
            lines = []
            for org_id in ot["roots"]:
                line = self._org_line(ot, org_id, 1)
                if line["unfoldable"]:
                    line["lines"] = self._org_children_lines(tree, ot, org_id, False, 2, nested=True)
                lines.append(line)
            return lines
        return self._lines_nested(tree, tree["roots"], 1)

    @api.model
    def get_report_data(self, options):
        tree = self._compute_tree(options)
        opts = tree["opts"]
        result = {
            "context": self._report_context(opts),
            "view_type": opts["view_type"],
            "statement_count": len(tree["statements"]),
        }
        if opts["view_type"] == VIEW_ORGANISATION:
            ot = self._org_tree(tree)
            lines = [self._org_line(ot, org_id, 1) for org_id in ot["roots"]]
            totals = [sum(ot["agg"][o][i] for o in ot["roots"]) for i in range(3)]
            result["columns"] = ot["columns"]
            result["column_totals"] = [
                [sum(ot["col_agg"][o][c][y] for o in ot["roots"]) for y in range(3)]
                for c in range(len(ot["columns"]))
            ]
        else:
            roots = tree["roots"]
            lines = [self._line_dict(tree, nid, 1) for nid in roots]
            totals = [sum(tree["aggregated"][r][i] for r in roots) for i in range(3)]
        result.update(
            # no approved data at all -> empty
            empty=not lines or not tree["own"],
            lines=lines,
            totals=dict(zip(AMOUNT_KEYS, totals)),
        )
        return result

    @api.model
    def check_has_data(self, options):
        """Raise the standard warning when nothing approved matches."""
        if self.get_report_data(options)["empty"]:
            raise UserError(_("No Expenditure Budget data found for the selected criteria."))
        return True

    # ------------------------------------------------------------------
    # Print: PDF + XLSX (same data as the screen, whole tree unfolded)
    # ------------------------------------------------------------------
    # same divisors / suffixes as the OWL report (systray "In K / M / B")
    _PRINT_DIVISORS = {
        "default": (1, ""),
        "k": (1000, "K"),
        "m": (1000000, "M"),
        "b": (1000000000, "B"),
    }

    @api.model
    def _print_amount_formatter(self, opts, print_options):
        currency = opts["company"].currency_id
        fmt = print_options.get("format") or "default"
        divisor, suffix = self._PRINT_DIVISORS.get(fmt, (1, ""))
        fixed = (print_options.get("scaling") or "fixed") == "fixed"
        try:
            dp = int(print_options.get("decimal_places", 2))
        except (TypeError, ValueError):
            dp = 2

        def format_amount(value):
            value = value or 0.0
            if divisor == 1 or (not fixed and abs(value) < divisor):
                return formatLang(self.env, value, digits=currency.decimal_places)
            return formatLang(self.env, value / divisor, digits=dp) + suffix

        return format_amount

    @api.model
    def _get_print_data(self, options, print_options=None):
        """Flat, print-ready rows of the whole report.

        ``print_options`` (from the OWL report):
            year_index      None = all years, else 0 / 1 / 2 (Organisation view)
            format / scaling / decimal_places   monetary display (PDF only)
        """
        print_options = print_options or {}
        tree = self._compute_tree(options)
        opts = tree["opts"]
        ctx = self._report_context(opts)
        is_org = opts["view_type"] == VIEW_ORGANISATION

        year_index = print_options.get("year_index")
        years = [year_index] if is_org and year_index in (0, 1, 2) else [0, 1, 2]

        def flatten(lines):
            for line in lines:
                yield line
                yield from flatten(line.get("lines") or [])

        rows = []
        if is_org:
            ot = self._org_tree(tree)
            columns = ot["columns"]
            for line in flatten(self._all_lines(tree)):
                values = [
                    (line["col_amounts"][c] or _zero())[y]
                    for c in range(len(columns)) for y in years
                ]
                rows.append(self._print_row(line, values))
            totals = [
                sum(ot["col_agg"][o][c][y] for o in ot["roots"])
                for c in range(len(columns)) for y in years
            ]
        else:
            columns = []
            for line in flatten(self._all_lines(tree)):
                rows.append(self._print_row(line, [line[k] for k in AMOUNT_KEYS]))
            totals = [
                sum(tree["aggregated"][r][i] for r in tree["roots"]) for i in range(3)
            ]

        labels = ctx["year_labels"]
        return {
            "context": ctx,
            "is_org": is_org,
            "budget_year": labels[years[0]] if len(years) == 1 else ctx["budget_year"],
            "year_labels": [labels[y] for y in years],
            "columns": [
                {"label": c.get("label") or c["name"], "subtitle": c.get("subtitle") or ""}
                for c in columns
            ],
            "rows": rows,
            "totals": totals,
            "empty": not rows or not tree["own"],
            "format_amount": self._print_amount_formatter(opts, print_options),
        }

    @api.model
    def _print_row(self, line, values):
        return {
            "level": line["level"],
            "code": line.get("code") or "",
            "name": line.get("name") or "",
            "bold": bool(line.get("unfoldable")) or line["level"] == 1,
            "values": values,
        }

    @api.model
    def action_print_pdf(self, options, print_options=None):
        """Called by the "Print PDF" button of the OWL report.
        Only the (small) options travel in the report URL; the lines are
        computed again in the report's _get_report_values."""
        if self._get_print_data(options, print_options)["empty"]:
            raise UserError(_("No Expenditure Budget data found for the selected criteria."))
        return self.env.ref(
            "tbip_expenditure_budget_report.action_report_expenditure_budget_pdf"
        ).report_action([], data={
            "options": options,
            "print_options": print_options or {},
        })

    @api.model
    def get_xlsx_report(self, options, print_options=None):
        """Called by the /tbip_expenditure_budget_report/xlsx controller.
        Amounts are written as real numbers (not K / M / B); amounts of
        10^15 and more are written as text (Excel 15-digit limit)."""
        if xlsxwriter is None:
            raise UserError(_("The Python library xlsxwriter is not installed."))
        data = self._get_print_data(options, print_options)
        if data["empty"]:
            raise UserError(_("No Expenditure Budget data found for the selected criteria."))
        ctx = data["context"]
        currency_dp = self.env["res.company"].browse(
            options.get("company_id")
        ).currency_id.decimal_places or 2
        num_format = "#,##0." + "0" * currency_dp

        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {"in_memory": True})
        ws = wb.add_worksheet(_("Expenditure Budget")[:31])

        f_title = wb.add_format({"bold": True, "font_size": 14})
        f_label = wb.add_format({"italic": True})
        f_value = wb.add_format({"bold": True})
        f_head = wb.add_format({
            "bold": True, "bg_color": "#F0F0F0", "border": 1,
            "align": "center", "valign": "vcenter", "text_wrap": True,
        })
        f_sub = wb.add_format({
            "italic": True, "font_size": 8, "bg_color": "#F0F0F0", "border": 1,
            "align": "center", "text_wrap": True,
        })
        f_total = wb.add_format({"bold": True, "top": 1, "bg_color": "#E9ECEF"})
        f_total_num = wb.add_format({
            "bold": True, "top": 1, "bg_color": "#E9ECEF", "num_format": num_format,
        })
        # amounts with more than 15 significant digits (Excel limit) are
        # written as right-aligned text so no digit is lost
        f_big = wb.add_format({"align": "right"})
        f_big_bold = wb.add_format({"align": "right", "bold": True})
        f_big_total = wb.add_format({
            "align": "right", "bold": True, "top": 1, "bg_color": "#E9ECEF",
        })
        cache = {}

        def write_amount(r, c, value, num_fmt, text_fmt):
            """Excel keeps only 15 significant digits: e.g. 21,222,222,609,922,256
            would become 21,222,222,609,922,300. Values from 10^15 upwards
            are written as text (exactly as on screen); smaller values stay
            real numbers, so SUM / formulas keep working for them."""
            value = value or 0.0
            if abs(value) < 1e15:
                ws.write_number(r, c, value, num_fmt)
            else:
                ws.write_string(
                    r, c, formatLang(self.env, value, digits=currency_dp), text_fmt
                )

        def fmt(level=1, bold=False, number=False):
            key = (level, bold, number)
            if key not in cache:
                props = {"bold": bold}
                if number:
                    props["num_format"] = num_format
                elif level > 1:
                    props["indent"] = level - 1
                cache[key] = wb.add_format(props)
            return cache[key]

        # ---- title + filters
        ws.write(0, 0, ctx["title"], f_title)
        filters = [(_("Budget Year"), data["budget_year"])]
        if data["is_org"]:
            filters.append((_("Organisation"), ctx["organisation"]))
        filters += [
            (_("Economic Segment Level"), ctx["coa_level_label"]),
            (_("View Type"), ctx["view_type_label"]),
        ]
        row = 2
        for label, value in filters:
            ws.write(row, 0, label, f_label)
            ws.write(row, 1, value, f_value)
            row += 1
        row += 1

        # ---- header
        n_years = len(data["year_labels"])
        if data["is_org"]:
            ws.merge_range(row, 0, row + 1, 0, _("Organisation Code"), f_head)
            ws.merge_range(row, 1, row + 1, 1, _("Organisation"), f_head)
            col = 2
            for c in data["columns"]:
                label = c["label"] + (f"\n({c['subtitle']})" if c["subtitle"] else "")
                if n_years > 1:
                    ws.merge_range(row, col, row, col + n_years - 1, label, f_head)
                else:
                    ws.write(row, col, label, f_head)
                for y, ylabel in enumerate(data["year_labels"]):
                    ws.write(row + 1, col + y, ylabel, f_sub)
                col += n_years
            ws.set_row(row, 36)
            row += 2
        else:
            ws.write(row, 0, _("Code"), f_head)
            ws.write(row, 1, _("Account"), f_head)
            for y, ylabel in enumerate(data["year_labels"]):
                ws.write(row, 2 + y, ylabel, f_head)
            row += 1
        ws.freeze_panes(row, 2)

        # ---- lines
        for line in data["rows"]:
            ws.write(row, 0, line["code"], fmt(line["level"], line["bold"]))
            ws.write(row, 1, line["name"], fmt(1, line["bold"]))
            for i, value in enumerate(line["values"]):
                write_amount(row, 2 + i, value, fmt(1, line["bold"], True),
                             f_big_bold if line["bold"] else f_big)
            row += 1

        # ---- total
        ws.write(row, 0, _("Total"), f_total)
        ws.write(row, 1, "", f_total)
        for i, value in enumerate(data["totals"]):
            write_amount(row, 2 + i, value, f_total_num, f_big_total)

        ws.set_column(0, 0, 22)
        ws.set_column(1, 1, 45)
        ws.set_column(2, 1 + max(len(data["totals"]), 1), 18)
        wb.close()

        filename = "%s - %s.xlsx" % (ctx["title"], data["budget_year"])
        return out.getvalue(), filename