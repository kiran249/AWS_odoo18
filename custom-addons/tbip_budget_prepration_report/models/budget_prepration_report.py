# -*- coding: utf-8 -*-
"""Budget Preparation Report - read-only report engine.

Flow (fully batched, no per-account search):
    1. search approved budget.preparation matching the filters       (1 query)
    2. _read_group budget.preparation.l2 by account / year_type / L1 and
       every existing drill-down dimension field                    (1 query)
         -> ``facts``: {(account, organisation, dimensions): [fy, fy+1, fy+2]}
       Organisation (Segment 1) and header dimensions come from the L1 /
       preparation of each group, so every L2 line is counted exactly once.
    3. own amounts per account are summed from the facts -> drill-down
       always reconciles with the consolidated figures
    4. load used accounts + all their ancestors, level by level
    5. presentation, driven by the wizard View Type:
         * Account / Economic Segment
             - account hierarchy tree (expand / Unfold All / Fold All)
             - leaf accounts drill into Source of Funding / Project / other
               L2 segments (no Organisation in this view)
         * Organisation
             - matrix: Organisation -> child Organisations as rows, every
               account of the selected Economic Sector Level (coa_level)
               as columns (only accounts used in the budget), each split
               into FY / FY+1 / FY+2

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


class BudgetPreprationReport(models.AbstractModel):
    _name = "tbip.budget.prepration.report"
    _description = "Budget Preparation Report Engine"

    _REPORT_GROUPS = (
        "account.group_account_readonly",
        "account.group_account_user",
    )

    # Source L2 field -> (report key, year_type filter).
    # Mirrors budget.preparation.l1._compute_balance():
    #   * FY   amount is taken from L2 lines with year_type = 'current'
    #   * FY+1 / FY+2 amounts are taken from every L2 line where set
    _AMOUNT_SOURCE = {
        "current_year_approved": ("current_year_amount", ("current",)),
        "plus_1_approved": ("plus_1_amount", None),
        "plus_2_approved": ("plus_2_amount", None),
    }

    # Budget Type -> one Budget Preparation menu action of tbip_budget_control
    # (hidden filter, kept for API compatibility). With NO Budget Type - the
    # normal case - the report takes the approved data of EVERY menu that
    # opens budget.preparation (Recurrent, Technical, EBFs, Capital
    # Expenditure, ... and any menu added later), see _get_all_menu_domains.
    _BUDGET_TYPE_ACTIONS = {
        "recurrent": "tbip_budget_control.action_budget_preparation",
        "capital": "tbip_budget_control.action_budget_preparation_capital",
    }

    # Technical Budget / EBFs are budget.planning records (tbip_budget_control),
    # not budget.preparation: their approved amounts are read from their own
    # menu actions and merged into the same facts.
    #   * Preparation of Technical Budget  (budget_category = technical_budget)
    #   * Preparation of EBFs              (budget_category = extra_budgetary_funds)
    # The Resource Envelope (general_budget) is a Planning menu -> not included.
    _PLANNING_ACTIONS = (
        "tbip_budget_control.action_budget_planning_technical",
        "tbip_budget_control.action_budget_planning_extra",
    )
    # budget.planning(.line/.line.detail) amount -> report year position
    _PLANNING_AMOUNTS = ("amt_current", "amt_plus_1", "amt_plus_2")

    # Drill-down dimensions below the Organisation (budget.preparation.segment1):
    # the analytic segments of budget.preparation.l2. segment1 on L2 is the
    # line's (sub-)Organisation, a child_of the preparation's segment1.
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
            raise AccessError(_("You are not allowed to view the Budget Preparation Report."))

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

        return {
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
            _logger.warning("Budget Preparation Report: cannot evaluate domain of %s", action)
            return expression.FALSE_DOMAIN

    @api.model
    def _get_menu_domain(self, budget_type):
        """Domain of one Budget Preparation menu action (FALSE if missing)."""
        action = self.env.ref(
            self._BUDGET_TYPE_ACTIONS.get(budget_type, ""), raise_if_not_found=False
        )
        if not action:
            return expression.FALSE_DOMAIN
        return self._eval_action_domain(action.sudo())

    @api.model
    def _get_preparation_menu_actions(self):
        """Window actions on budget.preparation that are reachable from a menu:
        Preparation of Recurrent / Technical Budget, Preparation of EBFs,
        Preparation of Capital Expenditure Budget, ... - found at run time,
        so a new Budget Preparation menu is included automatically."""
        menus = self.env["ir.ui.menu"].sudo().search(
            [("action", "=like", "ir.actions.act_window,%")]
        )
        actions = self.env["ir.actions.act_window"].sudo()
        for menu in menus:
            action = menu.action
            if action and action._name == "ir.actions.act_window" \
                    and action.res_model == "budget.preparation":
                actions |= action
        return actions

    @api.model
    def _get_all_menu_domains(self):
        """OR of the domains of every Budget Preparation menu."""
        actions = self._get_preparation_menu_actions()
        # the two known tbip_budget_control actions are ALWAYS included: a
        # menu may open them through a server / client action, which the
        # menu scan above cannot see
        for xmlid in self._BUDGET_TYPE_ACTIONS.values():
            action = self.env.ref(xmlid, raise_if_not_found=False)
            if action and action._name == "ir.actions.act_window":
                actions |= action.sudo()
        if not actions:
            return expression.FALSE_DOMAIN
        return expression.OR([self._eval_action_domain(action) for action in actions])

    @api.model
    def _get_budget_type_domain(self, budget_type):
        """Selected Budget Type -> that menu's domain.
        Empty (Budget Type is hidden) -> the data of ALL Budget Preparation
        menus: Recurrent, Technical, EBFs, Capital Expenditure, ..."""
        if budget_type:
            return self._get_menu_domain(budget_type)
        return self._get_all_menu_domains()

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
    def _get_approved_preparations(self, opts):
        # every state (draft, in progress, approved, ...) is reported,
        # active records only
        domain = self._get_budget_type_domain(opts["budget_type"]) + [
            ("fiscal_year_id", "=", opts["fiscal_year"].id),
        ] + self._active_domain("budget.preparation")
        if opts["organisation"]:
            # selected Organisation + every child Organisation below it
            org_ids = self._get_organisation_family_ids(opts["organisation"])
            domain.append(("segment1", "in", org_ids))
        # plain search -> ACLs and record rules of the current user apply
        return self.env["budget.preparation"].search(domain)

    @api.model
    def _get_l2_domain(self, opts, preparations):
        return [
            ("budget_preparation_l1_id.preparation_id", "in", preparations.ids),
            ("budget_preparation_l1_id.company_id", "=", opts["company"].id),
            ("account_id", "!=", False),
        ] + self._active_domain("budget.preparation.l2")

    @api.model
    def _get_dimension_fields(self):
        """Drill-down dimensions: [(path, field, comodel)].

        The existing analytic segments of budget.preparation.l2 (segment1 ..
        segment10). Each value is labelled with its Analytic Plan, e.g.
        "Source of Funding: ...", "Project: ...". Override to reorder/limit.
        """
        L2 = self.env["budget.preparation.l2"]
        return [
            ("l2", name, L2._fields[name].comodel_name)
            for name in self._DIMENSION_SEGMENTS
            if name in L2._fields and L2._fields[name].store
        ]

    @api.model
    def _get_facts(self, opts, preparations, dim_fields):
        """{(account_id, organisation_id, dims): [fy, fy+1, fy+2]}.

        One _read_group on L2; every L2 line lands in exactly one fact, so
        the facts are the single source for tree, organisation and
        drill-down figures (no join double counting).
        """
        facts = defaultdict(_zero)
        if not preparations:
            return facts

        L2 = self.env["budget.preparation.l2"].with_context(show_parent_account=True)
        l2_dims = [name for path, name, _c in dim_fields if path == "l2"]
        groupby = ["account_id", "year_type", "budget_preparation_l1_id"] + l2_dims
        aggregates = [f"{fname}:sum" for fname in self._AMOUNT_SOURCE]
        groups = L2._read_group(self._get_l2_domain(opts, preparations), groupby, aggregates)

        # Organisation (budget.preparation.segment1) + header dimensions per
        # L1, batched through prefetch
        l1_ids = {row[2].id for row in groups if row[2]}
        header = {}
        for l1 in self.env["budget.preparation.l1"].browse(l1_ids):
            prep = l1.preparation_id
            values = {}
            for path, name, _c in dim_fields:
                if path == "l1":
                    values[name] = l1[name].id
                elif path == "prep":
                    values[name] = prep[name].id
            header[l1.id] = (prep.segment1.id or NO_ORGANISATION, values)

        index = {key: i for i, key in enumerate(AMOUNT_KEYS)}
        n_group = len(groupby)
        for row in groups:
            account, year_type, l1 = row[0], row[1], row[2]
            org_id, values = header.get(l1.id, (NO_ORGANISATION, {}))
            l2_values = {name: rec.id for name, rec in zip(l2_dims, row[3:n_group])}
            # L2 segment1 only adds information when it is a sub-Organisation
            if l2_values.get("segment1") == org_id:
                l2_values["segment1"] = False
            dims = tuple(
                (l2_values if path == "l2" else values).get(name) or False
                for path, name, _c in dim_fields
            )
            bucket = facts[(account.id, org_id, dims)]
            for pos, (_fname, (key, year_types)) in enumerate(self._AMOUNT_SOURCE.items()):
                if year_types and year_type not in year_types:
                    continue
                bucket[index[key]] += row[n_group + pos] or 0.0
        return facts

    @api.model
    def _get_approved_plannings(self, opts):
        """Approved Technical Budget / EBF plannings of the Budget Year."""
        if opts["budget_type"] or "budget.planning" not in self.env:
            return None  # a single (hidden) Budget Type = budget.preparation only
        domains = []
        for xmlid in self._PLANNING_ACTIONS:
            action = self.env.ref(xmlid, raise_if_not_found=False)
            if action and action._name == "ir.actions.act_window":
                domains.append(self._eval_action_domain(action.sudo()))
        if not domains:
            return None
        # every state is reported (no approved-only filter), active only
        domain = expression.OR(domains) + [
            ("fiscal_year_id", "=", opts["fiscal_year"].id),
            ("company_id", "=", opts["company"].id),
        ] + self._active_domain("budget.planning")
        try:
            return self.env["budget.planning"].search(domain)
        except AccessError:
            return None

    @api.model
    def _add_planning_facts(self, opts, dim_fields, facts):
        """Merge the approved Technical Budget / EBF amounts into ``facts``.

        Source rows, each counted exactly once:
          * budget.planning.line.detail - the detail rows (Organisation =
            detail segment1, required)
          * budget.planning.line without detail rows and without child
            lines - amounts typed directly on a leaf line
        Parent / control lines are skipped: their amounts are roll-ups
        (income - expense) of their children and would count twice.
        Arrears, Surplus and FY-1 / FY-2 history are not budget amounts.
        """
        plannings = self._get_approved_plannings(opts)
        if not plannings:
            return facts
        org_family = (
            set(self._get_organisation_family_ids(opts["organisation"]))
            if opts["organisation"] else None
        )
        header_org = {p.id: p.segment1.id for p in plannings}
        aggregates = [f"{f}:sum" for f in self._PLANNING_AMOUNTS]

        def merge(model, domain, planning_field):
            Model = self.env[model].with_context(show_parent_account=True)
            dims_here = [n for _p, n, _c in dim_fields if n in Model._fields]
            groupby = ["account_id", planning_field] + dims_here
            n_group = len(groupby)
            domain = domain + self._active_domain(model)
            for row in Model._read_group(domain, groupby, aggregates):
                account, planning = row[0], row[1]
                seg = {n: rec.id for n, rec in zip(dims_here, row[2:n_group])}
                line_org = seg.get("segment1") or False
                org_id = header_org.get(planning.id) or line_org or NO_ORGANISATION
                if org_family is not None and (line_org or org_id) not in org_family:
                    continue
                if seg.get("segment1") == org_id:
                    seg["segment1"] = False  # same as the header -> no sub-Organisation
                dims = tuple(seg.get(n) or False for _p, n, _c in dim_fields)
                amounts = [row[n_group + i] or 0.0 for i in range(3)]
                if any(amounts):
                    _add(facts[(account.id, org_id, dims)], amounts)

        try:
            # 1) detail rows
            merge(
                "budget.planning.line.detail",
                [("planning_id", "in", plannings.ids), ("account_id", "!=", False)],
                "planning_id",
            )
            # 2) leaf lines with amounts typed directly (no details, no children)
            Line = self.env["budget.planning.line"]
            parent_ids = {
                parent.id for (parent,) in Line._read_group(
                    [("planning_id", "in", plannings.ids), ("parent_line_id", "!=", False)],
                    ["parent_line_id"],
                )
            }
            line_domain = [
                ("planning_id", "in", plannings.ids),
                ("account_id", "!=", False),
                ("detail_line_ids", "=", False),
            ]
            if parent_ids:
                line_domain.append(("id", "not in", list(parent_ids)))
            merge("budget.planning.line", line_domain, "planning_id")
        except AccessError:
            pass  # user cannot read Technical Budget / EBFs -> preparations only
        return facts

    @api.model
    def _get_own_amounts(self, opts, preparations):
        """{account_id: [fy, fy+1, fy+2]} - kept for backward compatibility."""
        return self._own_from_facts(
            self._get_facts(opts, preparations, self._get_dimension_fields())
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

        Only accounts that really belong to the chart hierarchy are kept:
        the top ancestor must be a 'view' (chapter) account, e.g. 60000000
        Expenses. Stand-alone accounts without a parent (Odoo's default
        1000 Cash, 6100 Salary Expenses, 9000000 Interim ... accounts) get
        coa_level = 1 from tbip_account_parent but are NOT part of the
        Economic Segment chart, so they are left out. Archived / deprecated
        accounts are left out too. Accounts WITH approved data are always
        shown by the report, whatever this filter says.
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
        model_name = {"l2": "budget.preparation.l2", "l1": "budget.preparation.l1",
                      "prep": "budget.preparation"}[path]
        return self.env[model_name].fields_get([fname], ["string"])[fname]["string"]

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
        preparations = self._get_approved_preparations(opts)
        dim_fields = self._get_dimension_fields()
        facts = self._get_facts(opts, preparations, dim_fields)
        # + approved Preparation of Technical Budget / Preparation of EBFs
        facts = self._add_planning_facts(opts, dim_fields, facts)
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
            "preparations": preparations,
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
        # accounts that end before the selected level drill into their segment
        # makeup (Source of Funding, Project, ...) - no Organisation here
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
    #   columns = top-level accounts (or the direct children of the
    #             selected Account), each split into FY / FY+1 / FY+2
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
            ([{"id", "code", "name", "coa_level"}, ...] ordered by COA level
             ascending, then account code,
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
        preparation's segment1), so child Organisations appear under their
        parent. Each fact is counted once on its own Organisation and rolled
        up the Organisation chain -> parent = own lines + child Orgs.
        """
        columns, mapping = self._get_org_columns(tree)
        col_index = {col["id"]: i for i, col in enumerate(columns)}
        seg1_idx = next(
            (i for i, (path, name, _c) in enumerate(tree["dim_fields"])
             if path == "l2" and name == "segment1"),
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
            "title": _("Budget Preparation Report"),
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
            "preparation_count": len(tree["preparations"]),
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
            # no approved data at all -> empty, even if the chart has accounts
            empty=not lines or not tree["own"],
            lines=lines,
            totals=dict(zip(AMOUNT_KEYS, totals)),
        )
        return result

    @api.model
    def check_has_data(self, options):
        """Raise the standard warning when nothing approved matches."""
        if self.get_report_data(options)["empty"]:
            raise UserError(_("No Budget Preparation data found for the selected criteria."))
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
            raise UserError(_("No Budget Preparation data found for the selected criteria."))
        return self.env.ref(
            "tbip_budget_prepration_report.action_report_budget_prepration_pdf"
        ).report_action([], data={
            "options": options,
            "print_options": print_options or {},
        })

    @api.model
    def get_xlsx_report(self, options, print_options=None):
        """Called by the /tbip_budget_prepration_report/xlsx controller.
        Amounts are written as real numbers (not K / M / B); amounts of
        10^15 and more are written as text (Excel 15-digit limit)."""
        if xlsxwriter is None:
            raise UserError(_("The Python library xlsxwriter is not installed."))
        data = self._get_print_data(options, print_options)
        if data["empty"]:
            raise UserError(_("No Budget Preparation data found for the selected criteria."))
        ctx = data["context"]
        currency_dp = self.env["res.company"].browse(
            options.get("company_id")
        ).currency_id.decimal_places or 2
        num_format = "#,##0." + "0" * currency_dp

        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {"in_memory": True})
        ws = wb.add_worksheet(_("Budget Preparation")[:31])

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