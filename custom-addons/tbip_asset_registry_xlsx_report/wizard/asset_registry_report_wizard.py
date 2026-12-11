# -*- coding: utf-8 -*-
"""Asset Registry XLSX Report wizard.

Flow:
    1. the wizard collects optional Organisation, Geolocation,
       Classification and Category filters (empty = all); assets of every
       state are reported
    2. ``action_print_xlsx`` checks that at least
       one asset matches (warning otherwise, no empty file) and returns an
       ``ir.actions.act_url`` pointing at the download controller
    3. the controller calls ``_generate_xlsx_report`` which searches the
       live Asset Registry (asset.asset) with the same domain and writes
       the workbook with xlsxwriter (same library / approach as
       tbip_budget_statement_report)

Nothing is written on asset.asset: every value comes from fields that
already exist in tbip_account_assets, tbip_account_asset_acquisition and
tbip_asset_monetisation_sale.
"""
import io
import re

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

try:
    import xlsxwriter
    from xlsxwriter.utility import xl_col_to_name
except ImportError:  # pragma: no cover
    xlsxwriter = None
    xl_col_to_name = None


# Analytic segment carrying each dimension on asset.asset
ORGANISATION_SEGMENT = "segment1"
GEOLOCATION_SEGMENT = "segment3"


# asset.encumbrance -> sale.order.monetisation_type
ENCUMBRANCE_MONETISATION_TYPE = {
    "sale_in_progress": "sale",
    "sold": "sale",
    "leased": "lease",
    "rented": "rental",
}

REPORT_TITLE = "ASSET REGISTRY REPORT"


class AssetRegistryReportWizard(models.TransientModel):
    _name = "tbip.asset.registry.report.wizard"
    _description = "Asset Registry Report Wizard"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    organisation_id = fields.Many2one(
        "account.analytic.account",
        string="Organisation",
        domain="[('plan_id.segments', '=', 'segment1'), "
               "'|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Optional. Segment 1 (Organisation) of the asset; assets of "
             "the child Organisations are included. Leave empty for all "
             "Organisations.",
    )
    geolocation_id = fields.Many2one(
        "account.analytic.account",
        string="Geolocation",
        domain="[('id', 'in', available_geolocation_ids)]",
        help="Optional. Segment 3 (Geolocation) of the asset. Only "
             "Geolocations used by active assets (of the selected "
             "Organisation, if any) are offered. Leave empty for all "
             "Geolocations.",
    )
    available_geolocation_ids = fields.Many2many(
        "account.analytic.account",
        compute="_compute_available_geolocation_ids",
    )
    classification_id = fields.Many2one(
        "asset.classification",
        string="Asset Classification",
    )
    category_id = fields.Many2one(
        "asset.category",
        string="Asset Category",
        domain="[('classification_id', '=', classification_id)] "
               "if classification_id else []",
        help="Optional. Sub-categories of the selected category are "
             "included.",
    )

    # ------------------------------------------------------------------
    # Selection / compute / onchange
    # ------------------------------------------------------------------
    @api.depends("company_id", "organisation_id")
    def _compute_available_geolocation_ids(self):
        Asset = self.env["asset.asset"]
        for wizard in self:
            groups = Asset._read_group(
                wizard._get_asset_domain(with_geolocation=False, with_options=False),
                groupby=[GEOLOCATION_SEGMENT],
            )
            wizard.available_geolocation_ids = [
                (6, 0, [geo.id for (geo,) in groups if geo])
            ]

    @api.onchange("company_id")
    def _onchange_company_id(self):
        org = self.organisation_id
        if org and org.company_id and org.company_id != self.company_id:
            self.organisation_id = False

    @api.onchange("organisation_id")
    def _onchange_organisation_id(self):
        if self.geolocation_id and self.geolocation_id not in self.available_geolocation_ids:
            self.geolocation_id = False

    @api.onchange("classification_id")
    def _onchange_classification_id(self):
        if (self.category_id and self.classification_id
                and self.category_id.classification_id != self.classification_id):
            self.category_id = False

    # ------------------------------------------------------------------
    # Domain
    # ------------------------------------------------------------------
    @api.model
    def _analytic_family_leaf(self, field_name, analytic):
        """Selected analytic account and its descendants when the project
        analytic hierarchy (parent_id) is installed, exact match otherwise."""
        if "parent_id" in self.env["account.analytic.account"]._fields:
            return (field_name, "child_of", analytic.id)
        return (field_name, "=", analytic.id)

    def _get_asset_domain(self, with_geolocation=True, with_options=True):
        self.ensure_one()
        domain = [
            ("company_id", "=", self.company_id.id),
        ]
        if self.organisation_id:
            domain.append(
                self._analytic_family_leaf(ORGANISATION_SEGMENT, self.organisation_id))
        if with_geolocation and self.geolocation_id:
            domain.append(
                self._analytic_family_leaf(GEOLOCATION_SEGMENT, self.geolocation_id))
        if with_options:
            if self.classification_id:
                domain.append(("classification_id", "=", self.classification_id.id))
            if self.category_id:
                domain.append(("category_id", "child_of", self.category_id.id))
        return domain

    # ------------------------------------------------------------------
    # Action
    # ------------------------------------------------------------------
    def action_print_xlsx(self):
        self.ensure_one()
        if xlsxwriter is None:
            raise UserError(_("The Python library xlsxwriter is not installed."))
        if not self.env["asset.asset"].search_count(self._get_asset_domain(), limit=1):
            raise UserError(_(
                "No assets found in the Asset Registry for the selected "
                "filters. Please change the filters and try again."))
        return {
            "type": "ir.actions.act_url",
            "url": "/tbip_asset_registry_xlsx_report/xlsx/%s" % self.id,
            "target": "self",
        }

    # ------------------------------------------------------------------
    # Report data
    # ------------------------------------------------------------------
    @api.model
    def _selection_label(self, model_name, field_name, value):
        if not value:
            return ""
        field = self.env[model_name]._fields[field_name]
        return dict(field._description_selection(self.env)).get(value, value)

    @api.model
    def _compute_age_years(self, acquisition_date, today):
        """Completed years between acquisition and today: month and day are
        taken into account (relativedelta), never a plain year subtraction."""
        if not acquisition_date:
            return None
        if acquisition_date > today:
            return 0
        return relativedelta(today, acquisition_date).years

    @api.model
    def _get_location_label(self, asset):
        geo = asset[GEOLOCATION_SEGMENT].display_name or ""
        chain = " / ".join(
            rec.name for rec in (asset.province_id, asset.district_id,
                                 asset.sub_district_id, asset.village_id)
            if rec
        )
        return "\n".join(part for part in (geo, chain) if part)

    @api.model
    def _get_monetisation_type_label(self, asset):
        mtype = ENCUMBRANCE_MONETISATION_TYPE.get(asset.encumbrance)
        if not mtype:
            return ""
        return self._selection_label("sale.order", "monetisation_type", mtype)

    def _prepare_report_rows(self, assets):
        today = fields.Date.context_today(self)
        rows = []
        for seq, asset in enumerate(assets, start=1):
            method = asset.acquisition_method_id
            acq_date = asset.acquisition_date
            vendor = asset.partner_id or asset.invoice_id.partner_id
            disposed = asset.state == "disposed"
            rows.append({
                "sequence": seq,
                "code": asset.code or "",
                "name": asset.name or "",
                "organisation": asset[ORGANISATION_SEGMENT].display_name or "",
                "location": self._get_location_label(asset),
                "classification": asset.classification_id.name or "",
                "category": asset.category_id.display_name or "",
                "acquisition_type": method.type_id.name or method.name or "",
                "acquisition_date": acq_date or None,
                "acquisition_year": acq_date.year if acq_date else None,
                "age": self._compute_age_years(acq_date, today),
                "acquisition_value": asset.acquisition_cost,
                "current_value": asset.net_book_value,
                "vendor": vendor.display_name or "",
                "disposal_status": _("Disposed") if disposed else _("Not Disposed"),
                "disposal_date": asset.disposal_date or None,
                "monetisation_type": self._get_monetisation_type_label(asset),
                "currency": asset.currency_id,
            })
        return rows

    def _get_filter_lines(self):
        self.ensure_one()
        # only the filters actually selected are printed
        lines = []
        if len(self.env.companies) > 1:
            lines.append((_("Company"), self.company_id.display_name))
        for label, record in (
                (_("Organisation"), self.organisation_id),
                (_("Geolocation"), self.geolocation_id),
                (_("Asset Classification"), self.classification_id),
                (_("Asset Category"), self.category_id)):
            if record:
                lines.append((label, record.display_name))
        return lines

    # ------------------------------------------------------------------
    # XLSX
    # ------------------------------------------------------------------
    def _get_columns(self, currency):
        """(header, row key, width, kind) in the required order."""
        suffix = " (%s)" % currency.name if currency else ""
        return [
            (_("Sl. No."), "sequence", 7, "int"),
            (_("Asset Code"), "code", 18, "text"),
            (_("Asset Name"), "name", 32, "text"),
            (_("Asset Owner"), "organisation", 28, "text"),
            (_("Location / Geolocation"), "location", 30, "text"),
            (_("Asset Classification"), "classification", 16, "text"),
            (_("Asset Category"), "category", 26, "text"),
            (_("Acquisition Type"), "acquisition_type", 16, "text"),
            (_("Acquisition Date"), "acquisition_date", 13, "date"),
            (_("Year of Acquisition"), "acquisition_year", 11, "int"),
            (_("Asset Age (Years)"), "age", 10, "int"),
            (_("Acquisition Value") + suffix, "acquisition_value", 18, "money"),
            (_("Current Asset Value") + suffix, "current_value", 18, "money"),
            (_("Vendor / Supplier"), "vendor", 26, "text"),
            (_("Disposal Status"), "disposal_status", 13, "text"),
            (_("Disposal Date"), "disposal_date", 13, "date"),
            (_("Asset Transaction Type (Sale / Lease / Rental)"), "monetisation_type", 18, "text"),
        ]

    def _generate_xlsx_report(self):
        """Return (xlsx bytes, filename). Called by the download controller."""
        self.ensure_one()
        if xlsxwriter is None:
            raise UserError(_("The Python library xlsxwriter is not installed."))

        assets = self.env["asset.asset"].search(
            self._get_asset_domain(), order="code, id")
        if not assets:
            raise UserError(_(
                "No assets found in the Asset Registry for the selected filters."))

        rows = self._prepare_report_rows(assets)
        currencies = assets.mapped("currency_id")
        single_currency = currencies if len(currencies) == 1 else False
        dp = (single_currency or self.company_id.currency_id).decimal_places
        num_format = "#,##0" + ("." + "0" * dp if dp else "")
        columns = self._get_columns(single_currency)
        last_col = len(columns) - 1

        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {"in_memory": True})
        ws = wb.add_worksheet(_("Asset Registry")[:31])

        # ---- formats
        base = {"font_name": "Calibri", "font_size": 10, "valign": "top"}
        cell = dict(base, border=1, border_color="#BFBFBF")
        f_title = wb.add_format(dict(
            base, bold=True, font_size=16, align="center", valign="vcenter",
            font_color="#FFFFFF", bg_color="#1F4E78", border=1))
        f_filter_label = wb.add_format(dict(
            base, bold=True, bg_color="#DDEBF7", border=1, border_color="#BFBFBF"))
        f_filter_value = wb.add_format(dict(
            base, border=1, border_color="#BFBFBF", text_wrap=True))
        f_head = wb.add_format(dict(
            base, bold=True, align="center", valign="vcenter", text_wrap=True,
            bg_color="#D9E1F2", border=1, border_color="#8EA9DB"))
        fmt = {
            "text": wb.add_format(dict(cell, text_wrap=True)),
            "int": wb.add_format(dict(cell, align="center")),
            "date": wb.add_format(dict(cell, align="center", num_format="dd/mm/yyyy")),
            "money": wb.add_format(dict(cell, num_format=num_format)),
        }
        f_total_label = wb.add_format(dict(
            cell, bold=True, align="right", bg_color="#F2F2F2"))
        f_total_money = wb.add_format(dict(
            cell, bold=True, bg_color="#F2F2F2", num_format=num_format))
        f_total_blank = wb.add_format(dict(cell, bg_color="#F2F2F2"))

        # ---- title (row 1, merged across all columns)
        ws.merge_range(0, 0, 0, last_col, REPORT_TITLE, f_title)
        ws.set_row(0, 30)

        # ---- filter block
        # (only selected filters; no block at all when none is selected)
        filter_lines = self._get_filter_lines()
        row = 2
        for label, value in filter_lines:
            ws.merge_range(row, 0, row, 2, label, f_filter_label)
            ws.merge_range(row, 3, row, 7, value or "", f_filter_value)
            row += 1
        if filter_lines:
            row += 1

        # ---- header
        header_row = row
        for col, (header, _key, width, _kind) in enumerate(columns):
            ws.write_string(header_row, col, header, f_head)
            ws.set_column(col, col, width)
        ws.set_row(header_row, 42)
        row += 1

        # ---- data
        first_data_row = row
        for line in rows:
            for col, (_header, key, _width, kind) in enumerate(columns):
                value = line[key]
                if value is None or value == "":
                    ws.write_blank(row, col, None, fmt[kind])
                elif kind == "date":
                    ws.write_datetime(row, col, value, fmt[kind])
                elif kind in ("int", "money"):
                    ws.write_number(row, col, value, fmt[kind])
                else:
                    ws.write_string(row, col, value, fmt[kind])
            row += 1
        last_data_row = row - 1

        ws.freeze_panes(header_row + 1, 0)  # header row only, no frozen columns
        ws.autofilter(header_row, 0, last_data_row, last_col)

        # ---- totals (only when every asset uses the same currency).
        # SUBTOTAL(9, ...) follows the Excel filter; the cached value keeps
        # LibreOffice / viewers without recalculation correct.
        if single_currency:
            money_cols = [i for i, c in enumerate(columns) if c[3] == "money"]
            ws.merge_range(row, 0, row, money_cols[0] - 1, _("Total"), f_total_label)
            for col in range(money_cols[0], last_col + 1):
                if col in money_cols:
                    key = columns[col][1]
                    col_letter = xl_col_to_name(col)
                    ws.write_formula(
                        row, col,
                        "=SUBTOTAL(9,%s%d:%s%d)" % (
                            col_letter, first_data_row + 1,
                            col_letter, last_data_row + 1),
                        f_total_money,
                        sum(line[key] or 0.0 for line in rows),
                    )
                else:
                    ws.write_blank(row, col, None, f_total_blank)

        # ---- print setup
        ws.set_landscape()
        ws.set_paper(9)  # A4
        ws.fit_to_pages(1, 0)
        ws.repeat_rows(header_row)
        ws.set_margins(left=0.3, right=0.3, top=0.5, bottom=0.5)
        ws.set_footer("&L&8%s&R&8&P / &N" % REPORT_TITLE.title())

        wb.close()

        org = re.sub(r'[\\/:*?"<>|]+', "-", self.organisation_id.display_name or "")
        filename = "Asset Registry Report - %s%s.xlsx" % (
            org + " - " if org else "",
            fields.Date.context_today(self).strftime("%Y-%m-%d"))
        return out.getvalue(), filename