from odoo import api, fields, models, _
from odoo.exceptions import UserError
from lxml import etree

# ---------------------------------------------------------------------------
# Revenue Receipt field mapping (matches revenue.receipt)
# ---------------------------------------------------------------------------
RR_MODEL = "revenue.receipt"
F_DATE = "date"
F_ORG = "segment1"
F_PAYER = "partner_id"
F_REV_ACCOUNT = "revenue_account_id"

F_AMOUNT = "amount"
F_CURRENCY = "currency_id"
F_PAYMENT_CATEGORY = "payment_mode_id.payment_category"
F_CHEQUE_NO = "cheque_number"
F_CHEQUE_STATUS = "cheque_status"
F_DEPOSIT_STATUS = "deposit_status"
F_VALIDATION_STATUS = "validation_status"
F_STATE = "state"

# report_type -> payment_category value on account.payment.mode
PAYMENT_CATEGORIES = {"cash": "cash", "cheque": "cheque"}
REPORT_TITLES = {"cash": "Cash Deposit Report", "cheque": "Cheque Deposit Report"}


class RevenueBankDepositReportWizard(models.TransientModel):
    _name = "revenue.bank.deposit.report.wizard"
    _description = "Revenue Deposit Report"

    report_type = fields.Selection(
        selection=[("cash", "Cash"), ("cheque", "Cheque")],
        default="cash",
        required=True,
    )
    wizard_state = fields.Selection(
        selection=[("filter", "Filter"), ("preview", "Preview")],
        default="filter",
    )
    preview_html = fields.Html(string="Preview", readonly=True, sanitize=False)

    date_from = fields.Date(string="Date From")
    date_to = fields.Date(string="Date To")
    revenue_account_id = fields.Many2one(
        "account.account",
        string="Revenue Account",
    )
    bank_journal_id = fields.Many2one(
        "account.journal",
        string="Bank",
        domain=[("type", "=", "bank")],
    )
    segment1 = fields.Many2one("account.analytic.account", string="Organization")

    # Selections are read from revenue.receipt so they always stay in sync
    state = fields.Selection(selection="_selection_state", string="Status")
    validation_status = fields.Selection(
        selection="_selection_validation_status", string="Validation Status")
    deposit_status = fields.Selection(
        selection="_selection_deposit_status", string="Deposit Status")
    cheque_status = fields.Selection(
        selection="_selection_cheque_status", string="Cheque Status")


    def _selection_validation_status(self):
        return self._rr_selection(F_VALIDATION_STATUS)
    def _rr_selection(self, fname):
        field = self.env[RR_MODEL]._fields.get(fname)
        return field._description_selection(self.env) if field else []

    def _selection_state(self):
        return self._rr_selection(F_STATE)

    def _selection_deposit_status(self):
        return self._rr_selection(F_DEPOSIT_STATUS)

    def _selection_cheque_status(self):
        return self._rr_selection(F_CHEQUE_STATUS)

    # ------------------------------------------------------------------
    # Defaults / views
    # ------------------------------------------------------------------
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        today = fields.Date.context_today(self)
        res.update({
            "date_from": today.replace(day=1),
            "date_to": today,
            "wizard_state": "filter",
        })
        return res

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        AnalyticPlan = self.env["account.analytic.plan"]
        AnalyticAccount = self.env["account.analytic.account"]

        plan = AnalyticPlan.search([("segments", "=", "segment1")], limit=1)
        if not plan:
            return res

        view_meta = res["views"].get("form")
        if not view_meta or not view_meta.get("arch"):
            return res

        arch_str = view_meta["arch"]
        try:
            arch = etree.fromstring(
                arch_str if isinstance(arch_str, bytes) else arch_str.encode("utf-8")
            )
        except Exception:
            return res

        allowed_ids = getattr(self.env.user, "allowed_segment1_ids", AnalyticAccount).ids
        if allowed_ids:
            domain = "[('id','child_of',%s),('block_entries','=',False)]" % allowed_ids
        else:
            domain = "[('plan_id','=',%s),('block_entries','=',False)]" % plan.id

        label = plan.name or "Segment 1"
        for node in arch.xpath("//field[@name='segment1']"):
            node.set("string", label)
            node.set("domain", domain)

        view_meta["arch"] = etree.tostring(arch, encoding="unicode")
        return res

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _is_cheque(self):
        return self.report_type == "cheque"

    def _get_report_title(self):
        return REPORT_TITLES.get(self.report_type, "Deposit Report")

    def _get_segment1_label(self):
        plan = self.env["account.analytic.plan"].search(
            [("segments", "=", "segment1")], limit=1)
        return plan.name or "Organization"

    def _bank_filter_value(self):
        """Value to compare against F_BANK, whatever model that field points to."""
        journal = self.bank_journal_id
        comodel = self.env[RR_MODEL]._fields[F_BANK].comodel_name
        if comodel == "account.account":
            return journal.default_account_id.id
        if comodel == "res.partner.bank":
            return journal.bank_account_id.id
        return journal.id  # account.journal

    def _prepare_domain(self):
        self.ensure_one()
        domain = [(F_PAYMENT_CATEGORY, "=", PAYMENT_CATEGORIES[self.report_type])]

        if self.date_from:
            domain.append((F_DATE, ">=", self.date_from))
        if self.date_to:
            domain.append((F_DATE, "<=", self.date_to))
        if self.revenue_account_id:
            domain.append((F_REV_ACCOUNT, "=", self.revenue_account_id.id))
        if self.segment1:
            domain.append((F_ORG, "=", self.segment1.id))
        if self.state:
            domain.append((F_STATE, "=", self.state))
        if self.validation_status:
            domain.append((F_VALIDATION_STATUS, "=", self.validation_status))
        if self.deposit_status:
            domain.append((F_DEPOSIT_STATUS, "=", self.deposit_status))
        if self._is_cheque() and self.cheque_status:
            domain.append((F_CHEQUE_STATUS, "=", self.cheque_status))
        return domain

    # ------------------------------------------------------------------
    # Column handling
    # ------------------------------------------------------------------
    def _get_column_defs(self):
        """fixed=True -> never collapsed into the header block."""
        cols = [
            {"key": "sl_no", "label": "Sl No", "fixed": True, "align": "center", "width": 4},
            {"key": "name", "label": "RR No", "field": "name", "fixed": True, "width": 10},
            {"key": "date", "label": "Date", "field": F_DATE, "width": 8},
            {"key": "org", "label": self._get_segment1_label(), "field": F_ORG, "width": 20},
            {"key": "payer", "label": "Payer", "field": F_PAYER, "width": 11},
            {"key": "rev_account", "label": "Revenue Account", "field": F_REV_ACCOUNT, "width": 15},
        ]
        if self._is_cheque():
            cols.append({"key": "cheque_no", "label": "Cheque No",
                         "field": F_CHEQUE_NO, "width": 8})

        cols.append({"key": "amount", "label": "Amount", "field": F_AMOUNT,
                     "fixed": True, "align": "right", "numeric": True, "width": 10})

        cols.append({"key": "state", "label": "Status",
                     "field": F_STATE, "width": 8})
        cols.append({"key": "deposit_status", "label": "Deposit Status",
                     "field": F_DEPOSIT_STATUS, "width": 9})
        if self._is_cheque():
            cols.append({"key": "cheque_status", "label": "Cheque Status",
                         "field": F_CHEQUE_STATUS, "width": 9})

        for c in cols:
            c.setdefault("fixed", False)
            c.setdefault("align", "left")
            c.setdefault("numeric", False)
            c.setdefault("width", 10)
        return cols

    def _check_rr_fields(self, columns):
        RR = self.env[RR_MODEL]
        needed = {F_DATE, F_ORG, F_REV_ACCOUNT, F_STATE, F_DEPOSIT_STATUS,F_VALIDATION_STATUS,
                  F_CURRENCY, F_AMOUNT, F_PAYMENT_CATEGORY.split(".")[0]}
        if self._is_cheque():
            needed.add(F_CHEQUE_STATUS)
        needed |= {c["field"] for c in columns if c.get("field")}
        missing = sorted(f for f in needed if f not in RR._fields)
        if missing:
            raise UserError(_("Report configuration error: fields not found on %s: %s")
                            % (RR_MODEL, ", ".join(missing)))

    def _fmt(self, rec, fname):
        """Generic display value for any field type."""
        field = rec._fields[fname]
        val = rec[fname]
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(val, "") if val else ""
        if field.type == "many2one":
            return val.display_name or ""
        if field.type in ("many2many", "one2many"):
            return ", ".join(val.mapped("display_name"))
        if field.type == "date":
            return val.strftime("%d/%m/%Y") if val else ""
        if field.type == "datetime":
            return (fields.Datetime.context_timestamp(self, val).strftime("%d/%m/%Y %H:%M")
                    if val else "")
        return str(val) if val not in (False, None) else ""

    def _sel_label(self, fname, value):
        return dict(self._rr_selection(fname)).get(value, "All") if value else "All"

    # ------------------------------------------------------------------
    # Report values
    # ------------------------------------------------------------------
    def _get_report_values(self):
        self.ensure_one()
        columns = self._get_column_defs()
        self._check_rr_fields(columns)

        records = self.env[RR_MODEL].search(
            self._prepare_domain(), order="%s asc, id asc" % F_DATE)

        # ---- rows & totals ----
        rows, totals = [], {}
        for idx, rec in enumerate(records, start=1):
            cur = rec[F_CURRENCY] or self.env.company.currency_id
            row = {}
            for col in columns:
                if col["key"] == "sl_no":
                    row["sl_no"] = str(idx)
                elif col["numeric"]:
                    row[col["key"]] = "{:,.2f} {}".format(
                        rec[col["field"]] or 0.0, cur.symbol or "")
                else:
                    row[col["key"]] = self._fmt(rec, col["field"])
            rows.append(row)
            t = totals.setdefault(cur, {"amount": 0.0, "count": 0})
            t["amount"] += rec[F_AMOUNT] or 0.0
            t["count"] += 1

        # ---- header info (filters) ----
        seg_label = self._get_segment1_label()
        header_info = {
            "Revenue Account": (self.revenue_account_id.display_name
                                if self.revenue_account_id else "All"),
            seg_label: self.segment1.display_name if self.segment1 else "All",
            "Status": self._sel_label(F_STATE, self.state),
            "Validation Status": self._sel_label(F_VALIDATION_STATUS, self.validation_status),
            "Deposit Status": self._sel_label(F_DEPOSIT_STATUS, self.deposit_status),
        }
        if self._is_cheque():
            header_info["Cheque Status"] = self._sel_label(F_CHEQUE_STATUS, self.cheque_status)

        # ---- collapse columns where every row has the same value ----
        collapsed = set()
        if len(rows) > 1:
            for col in columns:
                if col["fixed"]:
                    continue
                values = {r[col["key"]] for r in rows}
                if len(values) == 1:
                    collapsed.add(col["key"])
                    header_info[col["label"]] = values.pop() or "-"

        visible_columns = [c for c in columns if c["key"] not in collapsed]
        amount_index = next(i for i, c in enumerate(visible_columns) if c["key"] == "amount")

        return {
            "doc_ids": self.ids,
            "doc_model": self._name,
            "docs": self,
            "wizard": self,
            "report_title": self._get_report_title(),
            "date_from": self.date_from,
            "date_to": self.date_to,
            "rows": rows,
            "visible_columns": visible_columns,
            "header_info": list(header_info.items()),
            "totals": totals,
            "amount_index": amount_index,
            "trailing_cols": len(visible_columns) - amount_index - 1,
            "company": self.env.company,
        }

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "name": self._get_report_title(),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
            "context": dict(self.env.context, default_report_type=self.report_type),
        }

    def action_preview(self):
        html = self.env["ir.ui.view"]._render_template(
            "tbip_revenue_recording.revenue_bank_deposit_report_preview",
            self._get_report_values(),
        )
        self.write({"preview_html": html, "wizard_state": "preview"})
        return self._reopen()

    def action_print_pdf(self):
        return self.env.ref(
            "tbip_revenue_recording.action_revenue_bank_deposit_report_pdf"
        ).report_action(self)

    def action_back(self):
        self.write({"wizard_state": "filter", "preview_html": False})
        return self._reopen()