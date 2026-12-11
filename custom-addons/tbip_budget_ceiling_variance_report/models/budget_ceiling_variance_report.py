# -*- coding: utf-8 -*-
"""Budget Ceiling vs Estimate Variance Report - read-only report engine.

Source: budget.preparation.l1 (one record per account of a Budget
Preparation; form tbip_budget_control.view_budget_preparation_l1_form_current).

One line per L1 account of the selected Budget Year (FY only), grouped by
Organisation (top Organisation of the Segment 1 hierarchy, or the filter):

    Year | Organisation | Account | Ceiling Type | Proposed Amount |
    Deviation Amount | Total | Allowed Deviation

    Proposed Amount   = proposed_ceiling_amount
    Deviation Amount  = total_deviation_amount ("–" and 0 in totals for the
                        revenue ceiling types, see NO_DEVIATION_TYPES)
    Total             = Deviation Amount + Proposed Amount
    Allowed Deviation = balance (form Variance) = Proposed Amount - total of
                        the FY amounts of the L2 Details lines (off budget
                        lines excluded, see L1 _compute_balance)

Nothing is ever written: the report is a pure read of live data.
"""
import io
from collections import defaultdict

from odoo import api, models
from odoo.exceptions import AccessError, UserError

try:
    import xlsxwriter
except ImportError:  # pragma: no cover
    xlsxwriter = None

PREP_MODEL = "budget.preparation"
L1_MODEL = "budget.preparation.l1"
NO_ORGANISATION = 0

# amount column -> L1 field (FY only); "total" is computed
SOURCE_FIELDS = {
    "proposed": "proposed_ceiling_amount",
    "deviation": "total_deviation_amount",
    "allowed": "balance",
}
AMOUNT_KEYS = ("proposed", "deviation", "total", "allowed")

# Ceiling types with no Total Deviation (the L1 form
# view_budget_preparation_l1_form_current hides it for these). Matched on
# budget.ceiling.type.type (not the translatable name) so the check works in
# every language; the English names are the fallback for types without a code.
NO_DEVIATION_TYPES = ("tax", "non_tax", "technical_revenue", "centrally_managed")
NO_DEVIATION_NAMES = ("Tax", "Non-Tax", "Technical Revenue", "Centrally Managed Revenue")
NO_DEVIATION_LABEL = "–"

# ---------------------------------------------------------------------------
# Monetary display format (Default / K / M / B).
# Mirrors FORMAT_DIVISORS in tbip_monetary_formatter and
# MONETARY_FORMAT_DIVISORS in tbip_budget_circular_pdf_report.
# The selected format arrives in the options (`monetary_format`) from the
# wizard (kept in sync with the systray dropdown by
# static/src/js/ceiling_variance_monetary_format.js), with the context as
# fallback. No K/M/B suffix is rendered on values; the scale is stated once
# via _get_monetary_format_note().
# ---------------------------------------------------------------------------
MONETARY_FORMAT_DIVISORS = {
    "default": 1,
    "k": 1000,
    "m": 1000000,
    "b": 1000000000,
}


class BudgetCeilingVarianceReport(models.AbstractModel):
    _name = "tbip.budget.ceiling.variance.report"
    _description = "Budget Ceiling vs Estimate Variance Report Engine"

    _REPORT_GROUPS = (
        "account.group_account_readonly",
        "account.group_account_user",
    )

    # ------------------------------------------------------------------
    # Selections / helpers
    # ------------------------------------------------------------------
    @api.model
    def _get_analytic_parent_field(self):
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

    @api.model
    def _org_roots(self, org_ids, stop_id):
        """{organisation id: top Organisation id}; stops at the filter."""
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

    # ------------------------------------------------------------------
    # Monetary display format
    # ------------------------------------------------------------------
    @api.model
    def _get_report_monetary_format(self, options=None):
        """Effective format: the wizard option, falling back to the context."""
        fmt = str((options or {}).get("monetary_format") or "").lower()
        if fmt not in MONETARY_FORMAT_DIVISORS:
            fmt = str(self.env.context.get("monetary_format") or "").lower()
        return fmt if fmt in MONETARY_FORMAT_DIVISORS else "default"

    @api.model
    def _get_monetary_divisor(self, options=None):
        return MONETARY_FORMAT_DIVISORS[self._get_report_monetary_format(options)]

    @api.model
    def _get_monetary_format_note(self, options=None):
        """Scale note shown once above the amounts. Empty for Default."""
        fmt = self._get_report_monetary_format(options)
        if fmt == "k":
            return self.env._("Note: All values are in Thousands.")
        if fmt == "m":
            return self.env._("Note: All values are in Millions.")
        if fmt == "b":
            return self.env._("Note: All values are in Billions.")
        return ""

    @api.model
    def _has_deviation(self, ceiling_type):
        """False for the revenue ceiling types that have no Total Deviation."""
        if not ceiling_type:
            return True
        if ceiling_type.type:
            return ceiling_type.type not in NO_DEVIATION_TYPES
        return ceiling_type.with_context(lang="en_US").name not in NO_DEVIATION_NAMES

    @api.model
    def _fmt(self, value, currency, divisor=1):
        """Presentation only: divide by the selected unit, no K/M/B suffix."""
        return "{:,.{p}f}".format(
            (value or 0.0) / (divisor or 1),
            p=currency.decimal_places if currency else 2,
        )

    # ------------------------------------------------------------------
    # Options / security
    # ------------------------------------------------------------------
    @api.model
    def _check_report_access(self):
        if not any(self.env.user.has_group(g) for g in self._REPORT_GROUPS):
            raise AccessError(self.env._("You are not allowed to view the Budget Ceiling vs Estimate Variance Report."))

    @api.model
    def _prepare_options(self, options):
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
        fiscal_year = self.env["account.fiscal.year"].browse(_id("fiscal_year_id")).exists()
        if not fiscal_year:
            raise UserError(self.env._("Please select a Budget Year."))
        return {
            "company": company,
            "fiscal_year": fiscal_year,
            "organisation": self.env["account.analytic.account"].browse(_id("organisation_id")).exists(),
            "ceiling_type": self.env["budget.ceiling.type"].browse(_id("ceiling_type_id")).exists(),
            "account": self.env["account.account"].browse(_id("account_id")).exists(),
            "monetary_format": self._get_report_monetary_format(options),
        }

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    @api.model
    def _get_l1_domain(self, opts):
        domain = [
            ("preparation_id", "!=", False),
            ("preparation_id.active", "=", True),
            ("company_id", "=", opts["company"].id),
        ]
        if opts["fiscal_year"]:
            domain.append(("preparation_id.fiscal_year_id", "=", opts["fiscal_year"].id))
        if opts["organisation"]:
            domain.append(("preparation_id.segment1", "in",
                           self._get_organisation_family_ids(opts["organisation"])))
        if opts["ceiling_type"]:
            domain.append(("preparation_id.budget_ceiling_type_id", "=", opts["ceiling_type"].id))
        if opts["account"]:
            domain.append(("account_id", "=", opts["account"].id))
        return domain

    @api.model
    def _compute(self, options):
        opts = self._prepare_options(options)
        currency = opts["company"].currency_id
        divisor = MONETARY_FORMAT_DIVISORS[opts["monetary_format"]]
        # plain search -> ACLs and record rules of the current user apply
        l1_lines = self.env[L1_MODEL].with_context(show_parent_account=True).search(
            self._get_l1_domain(opts)
        )

        rows = []
        for l1 in l1_lines:
            prep = l1.preparation_id
            org = prep.segment1
            values = {key: l1[field] or 0.0 for key, field in SOURCE_FIELDS.items()}
            # no Total Deviation for revenue ceiling types: shown as "–",
            # left out of the totals, and Total = Proposed Amount
            has_deviation = self._has_deviation(prep.budget_ceiling_type_id)
            if not has_deviation:
                values["deviation"] = 0.0
            values["total"] = values["deviation"] + values["proposed"]
            # skip accounts with no amount at all
            if all(currency.is_zero(values[k]) for k in AMOUNT_KEYS):
                continue
            rows.append({
                "l1_id": l1.id,
                "year": l1.label_proposed_ceiling_amount or prep.fiscal_year_id.name or "",
                "org_id": org.id or NO_ORGANISATION,
                "organisation": org.display_name or self.env._("Without Organisation"),
                "account": l1.account_id.display_name or "",
                "account_code": l1.account_id.code or "",
                "ceiling_type": prep.budget_ceiling_type_id.display_name or "",
                "has_deviation": has_deviation,
                **values,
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

        def _totals(lines):
            return {k: sum(r[k] for r in lines) for k in AMOUNT_KEYS}

        def _format(amounts):
            return {k: self._fmt(amounts[k], currency, divisor) for k in AMOUNT_KEYS}

        groups = []
        for root_id, lines in by_root.items():
            lines.sort(key=lambda r: (r["org_id"] != root_id, r["organisation"].lower(),
                                      r["ceiling_type"], r["account_code"], r["account"]))
            totals = _totals(lines)
            for line in lines:
                line["fmt"] = _format(line)
                if not line["has_deviation"]:
                    line["fmt"]["deviation"] = NO_DEVIATION_LABEL
            groups.append({
                "org_id": root_id,
                "name": root_names.get(root_id, ""),
                "count": len(lines),
                "lines": lines,
                "totals": totals,
                "totals_fmt": _format(totals),
            })
        groups.sort(key=lambda g: (g["org_id"] == NO_ORGANISATION, g["name"].lower()))

        totals = _totals(rows)
        return {
            "opts": opts,
            "currency": currency,
            "groups": groups,
            "count": len(rows),
            "totals": totals,
            "totals_fmt": _format(totals),
        }

    @api.model
    def _report_context(self, opts):
        return {
            "title": self.env._("Budget Ceiling vs Estimate Variance Report"),
            "company": opts["company"].display_name,
            "budget_year": opts["fiscal_year"].display_name if opts["fiscal_year"] else self.env._("All Years"),
            "organisation": opts["organisation"].display_name if opts["organisation"] else self.env._("All Organisations"),
            # shown under the title only for a specific Organisation
            "organisation_name": opts["organisation"].display_name if opts["organisation"] else "",
            "ceiling_type": opts["ceiling_type"].display_name if opts["ceiling_type"] else self.env._("All Ceiling Types"),
            "account": (opts["account"].with_context(show_parent_account=True).display_name
                        if opts["account"] else self.env._("All Accounts")),
            "monetary_note": self._get_monetary_format_note(opts),
        }

    # ------------------------------------------------------------------
    # Public API (wizard preview, PDF, XLSX)
    # ------------------------------------------------------------------
    @api.model
    def _get_print_data(self, options):
        data = self._compute(options)
        return {
            "context": self._report_context(data["opts"]),
            "groups": data["groups"],
            "count": data["count"],
            "totals": data["totals"],
            "totals_fmt": data["totals_fmt"],
            "empty": not data["count"],
        }

    @api.model
    def check_has_data(self, options):
        if not self._compute(options)["count"]:
            raise UserError(self.env._("No Budget Preparation lines found for the selected criteria."))
        return True

    @api.model
    def action_print_pdf(self, options):
        """Only the small options travel in the report URL; the rows are
        computed again in _get_report_values."""
        self.check_has_data(options)
        return self.env.ref(
            "tbip_budget_ceiling_variance_report.action_report_budget_ceiling_variance_pdf"
        ).report_action([], data={"options": options})

    @api.model
    def get_xlsx_report(self, options):
        """Returns (content, filename) for the wizard Export Excel button."""
        if xlsxwriter is None:
            raise UserError(self.env._("The Python library xlsxwriter is not installed."))
        data = self._get_print_data(options)
        if data["empty"]:
            raise UserError(self.env._("No Budget Preparation lines found for the selected criteria."))
        ctx = data["context"]
        currency = self.env["res.company"].browse(options.get("company_id")).currency_id
        num_fmt = "#,##0" + ("." + "0" * currency.decimal_places if currency.decimal_places else "")
        divisor = self._get_monetary_divisor(options)

        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {"in_memory": True})
        ws = wb.add_worksheet(self.env._("Ceiling vs Estimate")[:31])

        f_title = wb.add_format({"bold": True, "font_size": 14})
        f_label = wb.add_format({"italic": True})
        f_value = wb.add_format({"bold": True})
        f_note = wb.add_format({"italic": True, "font_size": 9, "align": "right"})
        f_head = wb.add_format({"bold": True, "bg_color": "#F0F0F0", "border": 1,
                                "align": "center", "valign": "vcenter", "text_wrap": True})
        f_group = wb.add_format({"bold": True, "bg_color": "#E8EEF7", "border": 1})
        f_group_num = wb.add_format({"bold": True, "bg_color": "#E8EEF7", "border": 1, "num_format": num_fmt})
        f_cell = wb.add_format({"border": 1})
        f_center = wb.add_format({"border": 1, "align": "center"})
        f_num = wb.add_format({"border": 1, "num_format": num_fmt})
        f_na = wb.add_format({"border": 1, "align": "center"})
        f_total = wb.add_format({"bold": True, "bg_color": "#E9ECEF", "border": 1})
        f_total_num = wb.add_format({"bold": True, "bg_color": "#E9ECEF", "border": 1, "num_format": num_fmt})

        headers = (
            (self.env._("Year"), 10), (self.env._("Organisation"), 40), (self.env._("Account"), 40),
            (self.env._("Ceiling Type"), 26), (self.env._("Proposed Amount"), 22),
            (self.env._("Deviation Amount"), 22), (self.env._("Total"), 22), (self.env._("Allowed Deviation"), 22),
        )
        first_amount_col = 4
        last_col = len(headers) - 1
        for col, (_head, width) in enumerate(headers):
            ws.set_column(col, col, width)

        ws.merge_range(0, 0, 0, last_col, ctx["title"], f_title)
        row = 2
        # only when a specific Organisation is selected
        if ctx["organisation_name"]:
            ws.write(row, 0, self.env._("Organisation"), f_label)
            ws.write(row, 1, ctx["organisation_name"], f_value)
            row += 2

        # scale note once above the amount columns (empty for Default)
        if ctx.get("monetary_note"):
            ws.merge_range(row, first_amount_col, row, last_col, ctx["monetary_note"], f_note)
            row += 1

        for col, (head, _width) in enumerate(headers):
            ws.write(row, col, head, f_head)
        ws.freeze_panes(row + 1, 0)
        row += 1

        def _write_amounts(r, amounts, fmt):
            for c, key in enumerate(AMOUNT_KEYS, start=first_amount_col):
                ws.write_number(r, c, (amounts[key] or 0.0) / divisor, fmt)

        for group in data["groups"]:
            ws.merge_range(row, 0, row, first_amount_col - 1,
                           "%s (%s)" % (group["name"], group["count"]), f_group)
            _write_amounts(row, group["totals"], f_group_num)
            row += 1
            for line in group["lines"]:
                ws.write(row, 0, line["year"], f_center)
                ws.write(row, 1, line["organisation"], f_cell)
                ws.write(row, 2, line["account"], f_cell)
                ws.write(row, 3, line["ceiling_type"], f_cell)
                _write_amounts(row, line, f_num)
                if not line["has_deviation"]:
                    ws.write(row, first_amount_col + AMOUNT_KEYS.index("deviation"),
                             NO_DEVIATION_LABEL, f_na)
                row += 1

        ws.merge_range(row, 0, row, first_amount_col - 1, self.env._("Grand Total"), f_total)
        _write_amounts(row, data["totals"], f_total_num)

        wb.close()
        filename = "%s - %s.xlsx" % (ctx["title"], ctx["budget_year"])
        return out.getvalue(), filename