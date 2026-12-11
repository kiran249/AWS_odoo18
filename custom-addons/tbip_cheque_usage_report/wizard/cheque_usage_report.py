# -*- coding: utf-8 -*-
import base64
import io
from collections import OrderedDict, defaultdict

import xlsxwriter

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, format_datetime, formatLang


COUNT_COLUMNS = [
    ("book_count", "Books"),
    ("books_in_stock", "Books in Stock"),
    ("total_leaves", "Total Leaves"),
    ("unused_leaves", "Unused"),
    ("issued_leaves", "Issued (not cleared)"),
    ("used_leaves", "Used (cleared)"),
    ("cancelled_leaves", "Cancelled"),
    ("bounced_leaves", "Bounced / Failed"),
]


class ChequeUsageReport(models.TransientModel):
    _name = "cheque.usage.report"
    _description = "Cheque Book Usage Report"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    location_ids = fields.Many2many(
        "stock.location", string="Treasury Locations",
        domain="[('usage', '=', 'internal')]",
        help="Leave empty for all locations.")
    bank_account_ids = fields.Many2many(
        "res.partner.bank", string="Bank Accounts",
        help="Leave empty for all bank accounts.")
    product_ids = fields.Many2many(
        "product.product", string="Cheque Type / Booklet",
        domain="[('is_cheque_product', '=', True)]",
        help="Leave empty for all cheque products.")
    date_from = fields.Date(
        string="Cancelled / Bounced From",
        help="Period for the Cancelled and Bounced columns. Leave empty for all.")
    date_to = fields.Date(string="Cancelled / Bounced To")
    group_by_location = fields.Boolean(string="Group by Location", default=True)
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_filename = fields.Char()

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _book_domain(self):
        domain = [
            ("state", "in", ("approved", "completed")),
            ("company_id", "=", self.company_id.id),
        ]
        if self.location_ids:
            domain.append(("location_id", "child_of", self.location_ids.ids))
        if self.bank_account_ids:
            domain.append(("bank_account_id", "in", self.bank_account_ids.ids))
        if self.product_ids:
            domain.append(("product_id", "in", self.product_ids.ids))
        return domain

    def _in_period(self, date):
        if not (self.date_from or self.date_to):
            return True
        if not date:
            return False
        if self.date_from and date < self.date_from:
            return False
        if self.date_to and date > self.date_to:
            return False
        return True

    def _filters(self):
        filters = [(_("Company"), self.company_id.name)]
        filters.append((_("Locations"), ", ".join(self.location_ids.mapped("display_name")) or _("All")))
        if self.bank_account_ids:
            filters.append((_("Bank Accounts"), ", ".join(self.bank_account_ids.mapped("display_name"))))
        if self.product_ids:
            filters.append((_("Cheque Products"), ", ".join(self.product_ids.mapped("display_name"))))
        if self.date_from or self.date_to:
            filters.append((_("Cancelled / Bounced"), "%s - %s" % (
                format_date(self.env, self.date_from) if self.date_from else "...",
                format_date(self.env, self.date_to) if self.date_to else "...")))
        return filters

    def get_view_data(self):
        """Report data for the screen, the PDF and the XLSX (JSON-safe)."""
        self.ensure_one()
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_("'From' date must be before 'To' date."))
        counts_by_key = defaultdict(lambda: defaultdict(int))
        for book in self.env["cheque.book"].search(self._book_domain()):
            key = (
                book.location_id.id if self.group_by_location else 0,
                book.bank_account_id.id,
                book.product_id.id,
            )
            counts = counts_by_key[key]
            counts["book_count"] += 1
            if book.state == "approved":
                counts["books_in_stock"] += 1
            for leaf in book.leaf_ids:
                counts["total_leaves"] += 1
                cheque = leaf.cheque_management_id
                if leaf.state == "draft":
                    counts["unused_leaves"] += 1
                elif leaf.state == "issued":
                    counts["issued_leaves"] += 1
                elif leaf.state == "cleared":
                    counts["used_leaves"] += 1
                elif leaf.state == "cancelled" and self._in_period(cheque.cancelled_date):
                    counts["cancelled_leaves"] += 1
                elif leaf.state == "bounced" and self._in_period(cheque.bounced_date):
                    counts["bounced_leaves"] += 1

        Location = self.env["stock.location"]
        BankAccount = self.env["res.partner.bank"]
        Product = self.env["product.product"]

        def line(texts, counts):
            raw = dict(texts)
            raw.update({key: counts.get(key, 0) for key, _label in COUNT_COLUMNS})
            values = dict(texts)
            values.update({key: "{:,}".format(counts.get(key, 0)) for key, _label in COUNT_COLUMNS})
            return {"values": values, "raw": raw}

        def sum_counts(items):
            return {key: sum(i["raw"][key] for i in items) for key, _label in COUNT_COLUMNS}

        grouped_rows = defaultdict(list)
        for (location_id, bank_id, product_id), counts in counts_by_key.items():
            product = Product.browse(product_id)
            grouped_rows[location_id].append(line({
                "bank": BankAccount.browse(bank_id).display_name or "",
                "cheque_type": product.cheque_type_value_id.name or "",
                "booklet_type": product.booklet_type_value_id.name or product.display_name,
            }, counts))

        groups = []
        for location_id, rows in grouped_rows.items():
            rows.sort(key=lambda r: (r["raw"]["bank"], r["raw"]["cheque_type"], r["raw"]["booklet_type"]))
            group = line({}, sum_counts(rows))
            group.update({
                "label": Location.browse(location_id).display_name if location_id else _("All Locations"),
                "rows": rows,
            })
            groups.append(group)
        groups.sort(key=lambda g: g["label"])

        all_rows = [r for g in groups for r in g["rows"]]
        total = line({}, sum_counts(all_rows))
        total["label"] = _("Total")
        columns = [
            {"key": "bank", "label": _("Bank Account"), "numeric": False, "width": 40},
            {"key": "cheque_type", "label": _("Cheque Type"), "numeric": False, "width": 18},
            {"key": "booklet_type", "label": _("Booklet Type"), "numeric": False, "width": 18},
        ] + [{"key": key, "label": _(label), "numeric": True, "integer": True, "width": 14}
             for key, label in COUNT_COLUMNS]
        return {
            "title": _("Cheque Book Usage Report"),
            "filters": self._filters(),
            "columns": columns,
            "grouped": bool(self.group_by_location),
            "groups": groups,
            "total": total,
            "empty": not all_rows,
        }

    # ------------------------------------------------------------------
    # Screen / PDF / XLSX actions
    # ------------------------------------------------------------------
    def action_view_report(self):
        self.ensure_one()
        self.get_view_data()  # validates the filters before leaving the wizard
        return {
            "type": "ir.actions.client",
            "tag": "tbip_cheque_usage_report_view",
            "name": _("Cheque Book Usage Report"),
            "params": {"res_id": self.id},
        }

    def action_back_to_filters(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Cheque Book Usage Report"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref("tbip_cheque_usage_report.action_report_cheque_usage").report_action(self)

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
            "xlsx_filename": "cheque_book_usage_%s.xlsx" % fields.Date.context_today(self),
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=xlsx_file"
                   "&filename_field=xlsx_filename&download=true" % (self._name, self.id),
            "target": "self",
        }