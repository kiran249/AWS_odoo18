# -*- coding: utf-8 -*-
"""Budget Preparation Status Report - read-only report engine.

One row per Budget Preparation (budget.preparation), always grouped by
Organisation (top Organisation of the Segment 1 hierarchy, or the selected
Organisation filter):

    Preparation | Budget Year | Organization | Ceiling Type | Status

Filters: Company, Budget Year, Organisation (+ child Organisations),
Ceiling Type, Status. Every filter is optional except the Company.

The Ceiling Type field of budget.preparation is detected at run time
(Many2one or Selection), so the report does not depend on its exact name.
Nothing is ever written: the report is a pure read of live data.
"""
import io
import logging
from collections import Counter, defaultdict

from odoo import api, models
from odoo.exceptions import AccessError, UserError

try:
    import xlsxwriter
except ImportError:  # pragma: no cover
    xlsxwriter = None

_logger = logging.getLogger(__name__)

PREP_MODEL = "budget.preparation"
NO_ORGANISATION = 0


class BudgetPreprationStatusReport(models.AbstractModel):
    _name = "tbip.budget.prepration.status.report"
    _description = "Budget Preparation Status Report Engine"

    _REPORT_GROUPS = (
        "account.group_account_readonly",
        "account.group_account_user",
    )

    # tried first, in this order; else any stored *ceiling*type* field
    _CEILING_FIELD_NAMES = (
        "ceiling_type_id",
        "ceiling_type",
        "budget_ceiling_type_id",
        "budget_ceiling_type",
    )

    # ------------------------------------------------------------------
    # Field helpers
    # ------------------------------------------------------------------
    @api.model
    def _get_ceiling_field(self):
        """Ceiling Type field of budget.preparation (Many2one / Selection)."""
        Prep = self.env[PREP_MODEL]
        for name in self._CEILING_FIELD_NAMES:
            field = Prep._fields.get(name)
            if field and field.type in ("many2one", "selection"):
                return field
        for name, field in Prep._fields.items():
            if "ceiling" in name and "type" in name and field.store \
                    and field.type in ("many2one", "selection"):
                return field
        return None

    @api.model
    def _get_ceiling_type_selection(self):
        """Wizard Ceiling Type filter: [(value as str, label)]."""
        field = self._get_ceiling_field()
        if not field:
            return []
        if field.type == "selection":
            return list(field._description_selection(self.env))
        Comodel = self.env[field.comodel_name].sudo()
        return [(str(rec.id), rec.display_name) for rec in Comodel.search([])]

    @api.model
    def _get_status_selection(self):
        """Wizard Status filter = budget.preparation workflow states."""
        field = self.env[PREP_MODEL]._fields.get("state")
        if not field or field.type != "selection":
            return []
        return list(field._description_selection(self.env))

    @api.model
    def _get_analytic_parent_field(self):
        """Self-referencing parent Many2one of account.analytic.account."""
        Analytic = self.env["account.analytic.account"]
        field = Analytic._fields.get("parent_id")
        if field and field.type == "many2one" and field.comodel_name == Analytic._name:
            return "parent_id"
        for name, f in Analytic._fields.items():
            if f.type == "many2one" and f.comodel_name == Analytic._name and f.store:
                return name
        return False

    @api.model
    def _get_organisation_family_ids(self, organisation):
        """Selected Organisation + all descendants (cycle safe)."""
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

    # ------------------------------------------------------------------
    # Options / security
    # ------------------------------------------------------------------
    @api.model
    def _check_report_access(self):
        if not any(self.env.user.has_group(g) for g in self._REPORT_GROUPS):
            raise AccessError(self.env._("You are not allowed to view the Budget Preparation Status Report."))

    @api.model
    def _prepare_options(self, options):
        """Validate the raw JSON options and convert them to records."""
        self._check_report_access()
        options = options or {}

        def _id(key):
            try:
                return int(options.get(key) or 0)
            except (TypeError, ValueError):
                return 0

        company = self.env["res.company"].browse(_id("company_id")).exists()
        if not company or company.id not in self.env.user.company_ids.ids:
            raise UserError(self.env._("Please select a Company you have access to."))

        ceiling = options.get("ceiling_type") or False
        if ceiling and ceiling not in dict(self._get_ceiling_type_selection()):
            ceiling = False
        status = options.get("status") or False
        if status and status not in dict(self._get_status_selection()):
            status = False

        return {
            "company": company,
            "fiscal_year": self.env["account.fiscal.year"].browse(_id("fiscal_year_id")).exists(),
            "organisation": self.env["account.analytic.account"].browse(
                _id("organisation_id")).exists(),
            "ceiling_type": ceiling,
            "status": status,
        }

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    @api.model
    def _get_preparation_domain(self, opts):
        Prep = self.env[PREP_MODEL]
        domain = []
        if "active" in Prep._fields:
            domain.append(("active", "=", True))
        if "company_id" in Prep._fields:
            domain.append(("company_id", "=", opts["company"].id))
        if opts["fiscal_year"]:
            domain.append(("fiscal_year_id", "=", opts["fiscal_year"].id))
        if opts["organisation"]:
            # selected Organisation + every child Organisation below it
            domain.append(("segment1", "in", self._get_organisation_family_ids(opts["organisation"])))
        if opts["ceiling_type"]:
            field = self._get_ceiling_field()
            value = int(opts["ceiling_type"]) if field.type == "many2one" else opts["ceiling_type"]
            domain.append((field.name, "=", value))
        if opts["status"]:
            domain.append(("state", "=", opts["status"]))
        return domain

    @api.model
    def _get_preparations(self, opts):
        """Every Budget Preparation matching the filters, whatever its status
        and whether or not amounts are entered yet: a Draft preparation with
        no Details lines is exactly what a status report has to show.
        Plain search -> ACLs and record rules of the current user apply."""
        return self.env[PREP_MODEL].search(self._get_preparation_domain(opts))

    @api.model
    def _org_roots(self, org_ids, stop_id):
        """{organisation id: top Organisation id} following the analytic
        parent chain; stops at the selected Organisation filter."""
        parent_field = self._get_analytic_parent_field()
        Analytic = self.env["account.analytic.account"].with_context(active_test=False)
        parent = {}
        to_fetch = {oid for oid in org_ids if oid}
        while to_fetch:
            for rec in Analytic.browse(list(to_fetch)).exists():
                pid = rec[parent_field].id if parent_field else False
                parent[rec.id] = False if rec.id == stop_id else (pid or False)
            to_fetch = {p for p in parent.values() if p} - set(parent)
        roots = {}
        for oid in org_ids:
            current, seen = oid, set()
            while current and parent.get(current) and current not in seen:
                seen.add(current)
                current = parent[current]
            roots[oid] = current or NO_ORGANISATION
        return roots

    @api.model
    def _status_order(self):
        return {key: i for i, (key, _l) in enumerate(self._get_status_selection())}

    @api.model
    def _status_counts(self, keys):
        """[{key, label, count}] in workflow order."""
        labels = dict(self._get_status_selection())
        order = self._status_order()
        counts = Counter(k for k in keys if k)
        return [
            {"key": k, "label": labels.get(k, k), "count": counts[k]}
            for k in sorted(counts, key=lambda k: (order.get(k, len(order)), k))
        ]

    @api.model
    def _compute(self, options):
        opts = self._prepare_options(options)
        preparations = self._get_preparations(opts)
        ceiling = self._get_ceiling_field()
        ceiling_labels = (
            dict(ceiling._description_selection(self.env))
            if ceiling and ceiling.type == "selection" else {}
        )
        status_labels = dict(self._get_status_selection())

        rows = []
        for prep in preparations:
            org = prep.segment1
            if ceiling is None:
                ceiling_label = ""
            elif ceiling.type == "selection":
                ceiling_label = ceiling_labels.get(prep[ceiling.name], prep[ceiling.name] or "")
            else:
                ceiling_label = prep[ceiling.name].display_name or ""
            state = prep.state if "state" in prep._fields else False
            rows.append({
                "id": prep.id,
                "name": prep.name or prep.display_name or "",
                "budget_year": prep.fiscal_year_id.name or prep.fiscal_year_id.display_name or "",
                "org_id": org.id or NO_ORGANISATION,
                "organisation": org.display_name or self.env._("Without Organisation"),
                "ceiling_type": ceiling_label or "",
                "status": state or "",
                "status_label": status_labels.get(state, state or ""),
            })

        stop = opts["organisation"].id if opts["organisation"] else False
        roots = self._org_roots({r["org_id"] for r in rows}, stop)
        root_names = {
            rec.id: rec.display_name
            for rec in self.env["account.analytic.account"].with_context(active_test=False)
            .browse([r for r in set(roots.values()) if r]).exists()
        }
        root_names[NO_ORGANISATION] = self.env._("Without Organisation")

        by_root = defaultdict(list)
        for row in rows:
            by_root[roots.get(row["org_id"], NO_ORGANISATION)].append(row)

        groups = []
        for root_id, lines in by_root.items():
            # the top Organisation's own preparations first, then children
            lines.sort(key=lambda r: (r["org_id"] != root_id, r["organisation"].lower(),
                                      r["budget_year"], r["name"]))
            groups.append({
                "id": f"o{root_id}",
                "org_id": root_id,
                "name": root_names.get(root_id, ""),
                "count": len(lines),
                "statuses": self._status_counts(r["status"] for r in lines),
                "lines": lines,
            })
        groups.sort(key=lambda g: (g["org_id"] == NO_ORGANISATION, g["name"].lower()))
        return {
            "opts": opts,
            "groups": groups,
            "count": len(rows),
            "statuses": self._status_counts(r["status"] for r in rows),
        }

    # ------------------------------------------------------------------
    # Public API (wizard preview, PDF, XLSX)
    # ------------------------------------------------------------------
    @api.model
    def _report_context(self, opts):
        ceiling = opts["ceiling_type"]
        return {
            "title": self.env._("Budget Preparation Status Report"),
            "company": opts["company"].display_name,
            "budget_year": opts["fiscal_year"].display_name if opts["fiscal_year"] else self.env._("All Years"),
            "organisation": (
                opts["organisation"].display_name if opts["organisation"]
                else self.env._("All Organisations")
            ),
            # shown under the title only for a specific Organisation
            "organisation_name": opts["organisation"].display_name if opts["organisation"] else "",
            "ceiling_type": (
                dict(self._get_ceiling_type_selection()).get(ceiling, ceiling)
                if ceiling else self.env._("All Ceiling Types")
            ),
            "status": (
                dict(self._get_status_selection()).get(opts["status"], opts["status"])
                if opts["status"] else self.env._("All Statuses")
            ),
        }

    @api.model
    def check_has_data(self, options):
        if not self._compute(options)["count"]:
            raise UserError(self.env._("No Budget Preparation found for the selected criteria."))
        return True

    @api.model
    def _get_print_data(self, options):
        data = self._compute(options)
        return {
            "context": self._report_context(data["opts"]),
            "groups": data["groups"],
            "count": data["count"],
            "statuses": data["statuses"],
            "empty": not data["count"],
        }

    @api.model
    def action_print_pdf(self, options):
        """Wizard Print PDF button. Only the small options travel in the report
        URL; the rows are computed again in _get_report_values."""
        self.check_has_data(options)
        return self.env.ref(
            "tbip_budget_prepration_status_report.action_report_budget_prepration_status_pdf"
        ).report_action([], data={"options": options})

    @api.model
    def get_xlsx_report(self, options):
        """Called by the wizard Export Excel button."""
        if xlsxwriter is None:
            raise UserError(self.env._("The Python library xlsxwriter is not installed."))
        data = self._get_print_data(options)
        if data["empty"]:
            raise UserError(self.env._("No Budget Preparation found for the selected criteria."))
        ctx = data["context"]

        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {"in_memory": True})
        ws = wb.add_worksheet(self.env._("Preparation Status")[:31])

        f_title = wb.add_format({"bold": True, "font_size": 14})
        f_label = wb.add_format({"italic": True})
        f_value = wb.add_format({"bold": True})
        f_head = wb.add_format({
            "bold": True, "bg_color": "#F0F0F0", "border": 1,
            "align": "center", "valign": "vcenter", "text_wrap": True,
        })
        f_group = wb.add_format({"bold": True, "bg_color": "#E8EEF7", "border": 1, "text_wrap": True})
        f_cell = wb.add_format({"border": 1, "valign": "top", "text_wrap": True})
        f_cell_c = wb.add_format({"border": 1, "valign": "top", "align": "center"})
        f_total = wb.add_format({
            "bold": True, "top": 2, "bg_color": "#E9ECEF", "border": 1, "text_wrap": True,
        })

        # ---- title (+ Organisation only when a specific one is selected)
        ws.write(0, 0, ctx["title"], f_title)
        row = 2
        if ctx["organisation_name"]:
            ws.write(row, 0, self.env._("Organisation"), f_label)
            ws.write(row, 1, ctx["organisation_name"], f_value)
            row += 2

        # ---- header
        header_row = row
        headers = [self.env._("Preparation"), self.env._("Budget Year"), self.env._("Organization"),
                   self.env._("Ceiling Type"), self.env._("Status")]
        for col, label in enumerate(headers):
            ws.write(row, col, label, f_head)
        row += 1
        ws.freeze_panes(row, 0)

        # ---- groups + lines
        for group in data["groups"]:
            ws.merge_range(row, 0, row, 4, f"{group['name']} ({group['count']})", f_group)
            row += 1
            for line in group["lines"]:
                ws.write(row, 0, line["name"], f_cell)
                ws.write(row, 1, line["budget_year"], f_cell_c)
                ws.write(row, 2, line["organisation"], f_cell)
                ws.write(row, 3, line["ceiling_type"], f_cell)
                ws.write(row, 4, line["status_label"], f_cell_c)
                row += 1

        # ---- total
        ws.merge_range(row, 0, row, 4, self.env._("Total Preparations: %s", data["count"]), f_total)

        ws.set_column(0, 0, 16)
        ws.set_column(1, 1, 13)
        ws.set_column(2, 2, 70)
        ws.set_column(3, 3, 32)
        ws.set_column(4, 4, 20)
        ws.set_landscape()
        ws.set_paper(9)  # A4
        ws.fit_to_pages(1, 0)
        ws.repeat_rows(header_row)
        wb.close()

        filename = "%s - %s.xlsx" % (ctx["title"], ctx["budget_year"])
        return out.getvalue(), filename