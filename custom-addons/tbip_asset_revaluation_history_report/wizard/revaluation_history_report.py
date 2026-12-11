# -*- coding: utf-8 -*-
import base64
import io
from collections import OrderedDict, defaultdict

import xlsxwriter

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, format_datetime, formatLang


DIRECTION_LABELS = {"uplift": "Revaluation", "impairment": "Devaluation"}


class AssetRevaluationHistoryReport(models.TransientModel):
    _name = "asset.revaluation.history.report"
    _description = "Asset Revaluation History Report"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    date_from = fields.Date(string="Effective Date From")
    date_to = fields.Date(string="Effective Date To")
    category_ids = fields.Many2many("asset.category", string="Asset Categories")
    asset_ids = fields.Many2many("asset.asset", string="Assets")
    direction = fields.Selection(
        [("all", "All"), ("uplift", "Revaluation"), ("impairment", "Devaluation")],
        string="Valuation Type", required=True, default="all")
    include_pending = fields.Boolean(
        string="Include Pending Approval",
        help="Also list revaluations submitted but not yet approved.")
    group_by = fields.Selection(
        [("category", "Asset Category"), ("asset", "Asset"),
         ("direction", "Valuation Type"), ("none", "No Grouping")],
        string="Group By", required=True, default="category")
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_filename = fields.Char()

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _domain(self):
        states = ["approved", "pending_approval"] if self.include_pending else ["approved"]
        domain = [("state", "in", states), ("company_id", "=", self.company_id.id)]
        if self.date_from:
            domain.append(("revalue_date", ">=", self.date_from))
        if self.date_to:
            domain.append(("revalue_date", "<=", self.date_to))
        if self.category_ids:
            domain.append(("asset_id.category_id", "in", self.category_ids.ids))
        if self.asset_ids:
            domain.append(("asset_id", "in", self.asset_ids.ids))
        if self.direction != "all":
            domain.append(("direction", "=", self.direction))
        return domain

    def _filters(self):
        filters = [(_("Company"), self.company_id.name)]
        if self.date_from or self.date_to:
            filters.append((_("Effective Date"), "%s - %s" % (
                format_date(self.env, self.date_from) if self.date_from else "...",
                format_date(self.env, self.date_to) if self.date_to else "...")))
        filters.append((_("Group By"), dict(self._fields["group_by"]._description_selection(self.env))[self.group_by]))
        if self.category_ids:
            filters.append((_("Categories"), ", ".join(self.category_ids.mapped("display_name"))))
        if self.asset_ids:
            filters.append((_("Assets"), ", ".join(self.asset_ids.mapped("display_name"))))
        if self.direction != "all":
            filters.append((_("Valuation Type"), DIRECTION_LABELS[self.direction]))
        if self.include_pending:
            filters.append((_("Status"), _("Approved and pending")))
        return filters

    @staticmethod
    def _optional(record, fname):
        """Display value of an optional field (added by other modules)."""
        if fname not in record._fields or not record[fname]:
            return ""
        field = record._fields[fname]
        if field.type == "selection":
            return dict(field._description_selection(record.env)).get(record[fname], "")
        return str(record[fname])

    def _money(self, value):
        return formatLang(self.env, value, digits=2)

    def get_view_data(self):
        """Report data for the screen, the PDF and the XLSX (JSON-safe)."""
        self.ensure_one()
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_("'From' date must be before 'To' date."))
        rows = []
        for rec in self.env["asset.revalue"].search(self._domain(), order="revalue_date, id"):
            sign = 1 if rec.direction == "uplift" else -1
            snapshot = bool(rec.applied_on)
            change = rec.change_amount if snapshot else sign * rec.amount
            details = " / ".join(p for p in [
                (self._optional(rec, "revised_useful_life") + _(" yrs"))
                if self._optional(rec, "revised_useful_life") else "",
                self._optional(rec, "physical_condition"),
                self._optional(rec, "valuation_basis"),
            ] if p)
            texts = {
                "reference": (rec.name or "") + ("" if rec.state == "approved" else _(" (pending)")),
                "asset": rec.asset_id.display_name or "",
                "effective_date": format_date(self.env, rec.revalue_date),
                "direction": DIRECTION_LABELS.get(rec.direction, ""),
                "details": details,
                "committee_ref": self._optional(rec, "committee_report_ref"),
                "approved": "%s %s" % (rec.applied_by_id.name or "",
                                       format_datetime(self.env, rec.applied_on) if snapshot else ""),
            }
            values = dict(texts,
                          prior=self._money(rec.prior_nbv) if snapshot else "-",
                          new=self._money(rec.approved_nbv) if snapshot else "-",
                          change=self._money(change))
            raw = dict(texts,
                       prior=rec.prior_nbv if snapshot else "-",
                       new=rec.approved_nbv if snapshot else "-",
                       change=change)
            rows.append({"values": values, "raw": raw,
                         "category": rec.asset_id.category_id.display_name or _("Undefined"),
                         "direction_key": rec.direction})

        groups = OrderedDict()
        if self.group_by == "category":
            for row in sorted(rows, key=lambda r: r["category"]):
                groups.setdefault(row["category"], []).append(row)
        elif self.group_by == "asset":
            for row in sorted(rows, key=lambda r: r["raw"]["asset"]):
                groups.setdefault(row["raw"]["asset"], []).append(row)
        elif self.group_by == "direction":
            for key, label in DIRECTION_LABELS.items():
                groups[label] = [r for r in rows if r["direction_key"] == key]
        else:
            groups[_("All Revaluations")] = rows

        def summary(label, items):
            prior = sum(r["raw"]["prior"] for r in items if isinstance(r["raw"]["prior"], float))
            new = sum(r["raw"]["new"] for r in items if isinstance(r["raw"]["new"], float))
            change = sum(r["raw"]["change"] for r in items)
            return {
                "label": label,
                "values": {"prior": self._money(prior), "new": self._money(new),
                           "change": self._money(change)},
                "raw": {"prior": prior, "new": new, "change": change},
            }

        group_list = []
        for label, items in groups.items():
            if not items:
                continue
            group = summary("%s (%s)" % (label, len(items)), items)
            group["rows"] = items
            group_list.append(group)
        total = summary(_("Total (%s revaluations)") % len(rows), rows)
        columns = [
            {"key": "reference", "label": _("Reference"), "numeric": False, "width": 22},
            {"key": "asset", "label": _("Asset"), "numeric": False, "width": 30},
            {"key": "effective_date", "label": _("Effective Date"), "numeric": False, "width": 13},
            {"key": "direction", "label": _("Type"), "numeric": False, "width": 13},
            {"key": "prior", "label": _("Prior Value"), "numeric": True, "width": 16},
            {"key": "new", "label": _("New Value"), "numeric": True, "width": 16},
            {"key": "change", "label": _("Change"), "numeric": True, "width": 16},
            {"key": "details", "label": _("Useful Life / Condition / Basis"), "numeric": False, "width": 30},
            {"key": "committee_ref", "label": _("Committee Report"), "numeric": False, "width": 18},
            {"key": "approved", "label": _("Approved By / On"), "numeric": False, "width": 28},
        ]
        return {
            "title": _("Asset Revaluation History"),
            "filters": self._filters(),
            "columns": columns,
            "grouped": self.group_by != "none",
            "groups": group_list,
            "total": total,
            "empty": not rows,
            "note": _("Prior and new values are recorded when a revaluation is approved; "
                      "revaluations approved before this report was installed show \"-\"."),
        }

    # ------------------------------------------------------------------
    # Screen / PDF / XLSX actions
    # ------------------------------------------------------------------
    def action_view_report(self):
        self.ensure_one()
        self.get_view_data()  # validates the filters before leaving the wizard
        return {
            "type": "ir.actions.client",
            "tag": "tbip_revaluation_history_report_view",
            "name": _("Asset Revaluation History"),
            "params": {"res_id": self.id},
        }

    def action_back_to_filters(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Asset Revaluation History"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref("tbip_asset_revaluation_history_report.action_report_revaluation_history").report_action(self)

    def action_export_xlsx(self):
        self.ensure_one()
        data = self.get_view_data()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})
        sheet = workbook.add_worksheet(data["title"][:31])
        f_title = workbook.add_format({"bold": True, "font_size": 14})
        f_filter = workbook.add_format({"italic": True})
        f_head = workbook.add_format({"bold": True, "bg_color": "#F0F0F0", "bottom": 1})
        f_head_num = workbook.add_format({"bold": True, "bg_color": "#F0F0F0", "bottom": 1, "align": "right"})
        f_group = workbook.add_format({"bold": True})
        f_group_num = workbook.add_format({"bold": True, "num_format": "#,##0.00"})
        f_group_int = workbook.add_format({"bold": True, "num_format": "#,##0"})
        f_text = workbook.add_format({})
        f_indent = workbook.add_format({"indent": 2})
        f_num = workbook.add_format({"num_format": "#,##0.00"})
        f_int = workbook.add_format({"num_format": "#,##0"})
        f_red = workbook.add_format({"font_color": "#C00000"})
        f_red_indent = workbook.add_format({"font_color": "#C00000", "indent": 2})
        f_total = workbook.add_format({"bold": True, "bg_color": "#E9ECEF", "top": 1})
        f_total_num = workbook.add_format({"bold": True, "bg_color": "#E9ECEF", "top": 1, "num_format": "#,##0.00"})
        f_total_int = workbook.add_format({"bold": True, "bg_color": "#E9ECEF", "top": 1, "num_format": "#,##0"})

        columns = data["columns"]
        sheet.write(0, 0, data["title"], f_title)
        sheet.write(1, 0, "    ".join("%s: %s" % (label, value) for label, value in data["filters"]), f_filter)
        row = 3
        for col, column in enumerate(columns):
            sheet.write(row, col, column["label"], f_head_num if column["numeric"] else f_head)

        def write_line(line, label, text_fmt, num_fmt, int_fmt, first_fmt=None):
            nonlocal row
            row += 1
            for col, column in enumerate(columns):
                key = column["key"]
                if col == 0 and label is not None:
                    sheet.write(row, col, label, first_fmt or text_fmt)
                    continue
                raw = line["raw"].get(key)
                if column["numeric"] and isinstance(raw, (int, float)):
                    sheet.write_number(row, col, raw, int_fmt if column.get("integer") else num_fmt)
                else:
                    sheet.write(row, col, line["values"].get(key, ""),
                                (first_fmt or text_fmt) if col == 0 else text_fmt)

        for group in data["groups"]:
            if data["grouped"]:
                write_line(group, group["label"], f_group, f_group_num, f_group_int)
            for line in group["rows"]:
                red = line.get("danger")
                write_line(line, None, f_red if red else f_text, f_num, f_int,
                           first_fmt=(f_red_indent if red else f_indent) if data["grouped"] else None)
        write_line(data["total"], data["total"]["label"], f_total, f_total_num, f_total_int)
        for col, column in enumerate(columns):
            sheet.set_column(col, col, column.get("width", 16))
        workbook.close()
        self.write({
            "xlsx_file": base64.b64encode(output.getvalue()),
            "xlsx_filename": "asset_revaluation_history_%s.xlsx" % fields.Date.context_today(self),
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=xlsx_file"
                   "&filename_field=xlsx_filename&download=true" % (self._name, self.id),
            "target": "self",
        }