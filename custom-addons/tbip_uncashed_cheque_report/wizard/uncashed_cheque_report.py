# -*- coding: utf-8 -*-
import base64
import io
from collections import OrderedDict, defaultdict

import xlsxwriter

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, format_datetime, formatLang


AGING = [
    ("0_30", "0-30 days"),
    ("31_60", "31-60 days"),
    ("61_90", "61-90 days"),
    ("over_90", "Over 90 days"),
]


class UncashedChequeReport(models.TransientModel):
    _name = "uncashed.cheque.report"
    _description = "Uncashed Cheque Report"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    as_of_date = fields.Date(
        string="As of Date", required=True, default=fields.Date.context_today,
        help="Cheques issued on or before this date and not cashed, "
             "cancelled or bounced by this date.")
    location_ids = fields.Many2many(
        "stock.location", string="Treasury Locations",
        domain="[('usage', '=', 'internal')]")
    bank_account_ids = fields.Many2many("res.partner.bank", string="Bank Accounts")
    partner_ids = fields.Many2many("res.partner", string="Payees")
    min_days = fields.Integer(string="Minimum Days Outstanding")
    only_stale = fields.Boolean(string="Stale Cheques Only")
    stale_days = fields.Integer(
        string="Stale After (days)", readonly=True,
        default=lambda self: self.env.company.cheque_stale_days)
    group_by = fields.Selection(
        [("bank", "Bank Account"), ("location", "Location"),
         ("aging", "Aging"), ("none", "No Grouping")],
        string="Group By", required=True, default="bank")
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_filename = fields.Char()

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _cheque_domain(self):
        domain = [
            ("issue_date", "<=", self.as_of_date),
            ("state", "in", ("issued", "cleared", "bounced", "cancelled")),
        ]
        if self.location_ids:
            domain.append(("location_id", "child_of", self.location_ids.ids))
        if self.bank_account_ids:
            domain.append(("bank_account_id", "in", self.bank_account_ids.ids))
        if self.partner_ids:
            domain.append(("party_id", "in", self.partner_ids.ids))
        return domain

    def _uncashed_as_of(self, cheque):
        """Still outstanding on the as-of date: issued, or settled only after it."""
        if cheque.state == "issued":
            return True
        closing_date = {
            "cleared": cheque.cleared_date,
            "bounced": cheque.bounced_date,
            "cancelled": cheque.cancelled_date,
        }.get(cheque.state)
        return bool(closing_date) and closing_date > self.as_of_date

    @staticmethod
    def _aging(days):
        if days <= 30:
            return "0_30"
        if days <= 60:
            return "31_60"
        if days <= 90:
            return "61_90"
        return "over_90"

    def _filters(self):
        filters = [(_("As of"), format_date(self.env, self.as_of_date))]
        filters.append((_("Group By"), dict(self._fields["group_by"]._description_selection(self.env))[self.group_by]))
        if self.stale_days:
            filters.append((_("Stale After"), _("%s days") % self.stale_days))
        if self.location_ids:
            filters.append((_("Locations"), ", ".join(self.location_ids.mapped("display_name"))))
        if self.bank_account_ids:
            filters.append((_("Bank Accounts"), ", ".join(self.bank_account_ids.mapped("display_name"))))
        if self.partner_ids:
            filters.append((_("Payees"), ", ".join(self.partner_ids.mapped("display_name"))))
        if self.min_days:
            filters.append((_("Outstanding At Least"), _("%s days") % self.min_days))
        if self.only_stale:
            filters.append((_("Showing"), _("Stale cheques only")))
        return filters

    def _amount_summary(self, items):
        """Total amount per currency: number when one currency, text otherwise."""
        amounts = OrderedDict()
        for item in items:
            currency = self.env["res.currency"].browse(item["currency_id"])
            amounts[currency] = amounts.get(currency, 0.0) + item["raw"]["amount"]
        display = " / ".join(formatLang(self.env, amount, currency_obj=currency)
                             for currency, amount in amounts.items())
        raw = list(amounts.values())[0] if len(amounts) == 1 else display
        return display, raw

    def get_view_data(self):
        """Report data for the screen, the PDF and the XLSX (JSON-safe)."""
        self.ensure_one()
        aging_labels = dict(AGING)
        rows = []
        for cheque in self.env["cheque.management"].search(
                self._cheque_domain(), order="issue_date, id"):
            if not self._uncashed_as_of(cheque):
                continue
            days = (self.as_of_date - cheque.issue_date).days
            is_stale = bool(self.stale_days) and days >= self.stale_days
            if days < self.min_days or (self.only_stale and not is_stale):
                continue
            currency = cheque.currency_id or self.company_id.currency_id
            aging = self._aging(days)
            texts = {
                "cheque_number": cheque.serial_number or cheque.cheque_number or "",
                "bank": cheque.bank_account_id.display_name or "",
                "location": cheque.location_id.display_name or "",
                "issue_date": format_date(self.env, cheque.issue_date),
                "payment": cheque.payment_id.display_name or "",
                "payee": cheque.party_id.display_name or "",
                "aging": aging_labels[aging] + (_(" (stale)") if is_stale else ""),
            }
            values = dict(texts, amount=formatLang(self.env, cheque.cheque_amount, currency_obj=currency),
                          days=str(days))
            raw = dict(texts, amount=cheque.cheque_amount, days=days)
            rows.append({"values": values, "raw": raw, "danger": is_stale,
                         "currency_id": currency.id, "aging_key": aging})

        groups = OrderedDict()
        if self.group_by == "aging":
            for key, label in AGING:
                groups[label] = [r for r in rows if r["aging_key"] == key]
        elif self.group_by in ("bank", "location"):
            for row in sorted(rows, key=lambda r: r["raw"][self.group_by]):
                groups.setdefault(row["raw"][self.group_by] or _("Undefined"), []).append(row)
        else:
            groups[_("All Cheques")] = rows

        def summary(label, items):
            display, raw = self._amount_summary(items)
            return {"label": label, "values": {"amount": display, "days": ""},
                    "raw": {"amount": raw}}

        group_list = []
        for label, items in groups.items():
            if not items:
                continue
            group = summary("%s (%s)" % (label, len(items)), items)
            group["rows"] = items
            group_list.append(group)
        total = summary(_("Total (%s cheques)") % len(rows), rows)
        columns = [
            {"key": "cheque_number", "label": _("Cheque No."), "numeric": False, "width": 18},
            {"key": "bank", "label": _("Bank Account"), "numeric": False, "width": 32},
            {"key": "location", "label": _("Location"), "numeric": False, "width": 20},
            {"key": "issue_date", "label": _("Issue Date"), "numeric": False, "width": 13},
            {"key": "payment", "label": _("Payment"), "numeric": False, "width": 20},
            {"key": "payee", "label": _("Payee"), "numeric": False, "width": 24},
            {"key": "amount", "label": _("Amount"), "numeric": True, "width": 18},
            {"key": "days", "label": _("Days"), "numeric": True, "integer": True, "width": 8},
            {"key": "aging", "label": _("Aging"), "numeric": False, "width": 18},
        ]
        return {
            "title": _("Uncashed Cheque Report"),
            "filters": self._filters(),
            "columns": columns,
            "grouped": self.group_by != "none",
            "groups": group_list,
            "total": total,
            "empty": not rows,
            "note": _("Stale cheques are shown in red.") if self.stale_days else "",
        }

    # ------------------------------------------------------------------
    # Screen / PDF / XLSX actions
    # ------------------------------------------------------------------
    def action_view_report(self):
        self.ensure_one()
        self.get_view_data()  # validates the filters before leaving the wizard
        return {
            "type": "ir.actions.client",
            "tag": "tbip_uncashed_cheque_report_view",
            "name": _("Uncashed Cheque Report"),
            "params": {"res_id": self.id},
        }

    def action_back_to_filters(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Uncashed Cheque Report"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref("tbip_uncashed_cheque_report.action_report_uncashed_cheque").report_action(self)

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
            "xlsx_filename": "uncashed_cheques_%s.xlsx" % fields.Date.context_today(self),
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=xlsx_file"
                   "&filename_field=xlsx_filename&download=true" % (self._name, self.id),
            "target": "self",
        }