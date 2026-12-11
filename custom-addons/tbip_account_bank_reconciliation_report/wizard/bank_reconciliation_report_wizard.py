# Copyright 2026
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError
import base64


class BankReconciliationReportWizard(models.TransientModel):
    _name = "bank.reconciliation.report.wizard"
    _description = "ImpactPRO Bank Reconciliation Report Wizard"

    date = fields.Date(
        string="As of Date",
        required=True,
        default=fields.Date.context_today,
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Bank Journal",
        domain=[("type", "in", ("bank", "cash"))],
        required=True,
    )
    bank_balance = fields.Monetary(
        string="Bank Statement Balance",
        help="The closing balance shown on the bank's own statement as of the "
        "report date. If left at zero the report will try to use the latest "
        "imported bank statement ending balance.",
        currency_field="company_currency_id",
    )
    foreign_currency = fields.Boolean(
        string="Foreign Currency Account",
        help="Tick to show both the foreign-currency amount and the company "
        "currency amount (dual columns), like the PACT report.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    company_currency_id = fields.Many2one(
        related="company_id.currency_id",
        string="Company Currency",
        readonly=True,
    )
    monetary_format = fields.Selection(
        [
            ("default", "Default"),
            ("k", "In K (Thousands)"),
            ("m", "In M (Millions)"),
            ("b", "In B (Billions)"),
        ],
        string="Amount Format",
        default="default",
        required=True,
        help="How amounts are displayed in the report and review:\n"
        "Default: normal (e.g. 300,000.00)\n"
        "In K: thousands (e.g. 300.00K)\n"
        "In M: millions (e.g. 0.30M)\n"
        "In B: billions (e.g. 0.0003B)",
    )
    show_summary = fields.Boolean(
        string="Include Summary Page",
        default=True,
        help="Show the first (two-sided summary) page of the report.",
    )
    only_with_records = fields.Boolean(
        string="Skip Empty Sections",
        default=True,
        help="When ticked, a section that has no records is left out of the "
        "report, so there are no blank section pages.",
    )
    show_deposit_in_transit = fields.Boolean(string="Deposit in Transit", default=True)
    show_check_outstanding = fields.Boolean(string="Check Outstanding", default=True)
    show_payment_not_in_bank = fields.Boolean(
        string="Payment not recorded in Bank St.", default=True
    )
    show_deposit_not_in_gl = fields.Boolean(
        string="Deposit not recorded in G/L", default=True
    )
    show_payment_not_in_gl = fields.Boolean(
        string="Payment not recorded in G/L", default=True
    )
    show_correction_deposits = fields.Boolean(
        string="Correction for Deposits", default=True
    )
    show_correction_payments = fields.Boolean(
        string="Correction in Payments", default=True
    )

    @api.onchange("journal_id")
    def _onchange_journal_id(self):
        # Auto-detect foreign currency and try to prefill the bank balance.
        for wiz in self:
            if wiz.journal_id and wiz.journal_id.currency_id:
                wiz.foreign_currency = (
                    wiz.journal_id.currency_id != wiz.company_id.currency_id
                )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_bank_account(self):
        self.ensure_one()
        account = self.journal_id.default_account_id
        if not account:
            raise UserError(
                "The selected journal has no default account configured."
            )
        return account

    def _get_bank_balance(self):
        """Bank statement closing balance. Use the manual value if given,
        else the journal's current statement balance (the same figure the
        reconciliation screen shows as 'Global Balance'), falling back to the
        latest formal bank statement's ending balance."""
        self.ensure_one()
        if self.bank_balance:
            return self.bank_balance
        # Prefer the live statement balance used by the reconciliation screen,
        # so the report and that screen always agree.
        current = getattr(
            self.journal_id, "current_statement_balance", False
        )
        if current not in (False, None):
            return current
        statement = self.env["account.bank.statement"].search(
            [
                ("journal_id", "=", self.journal_id.id),
                ("date", "<=", self.date),
            ],
            order="date desc, id desc",
            limit=1,
        )
        return statement.balance_end_real or statement.balance_end or 0.0

    def _amounts(self, line, is_statement_line=False):
        """Return (foreign_amount, company_amount) for a given record."""
        self.ensure_one()
        if is_statement_line:
            company_amt = line.amount
            foreign_amt = line.amount_currency or line.amount
        else:
            company_amt = line.balance
            foreign_amt = line.amount_currency or line.balance
        if not self.foreign_currency:
            foreign_amt = company_amt
        return foreign_amt, company_amt

    # ------------------------------------------------------------------
    # The 7 reconciliation sections
    # Each returns a list of dicts:
    #   {reference, amount, amount_fc, date, remark}
    # amount     = company currency
    # amount_fc  = foreign currency (== amount when not foreign_currency)
    # ------------------------------------------------------------------
    def _base_ml_domain(self):
        """Journal items on the bank GL account, posted, up to the date."""
        return [
            ("account_id", "=", self._get_bank_account().id),
            ("parent_state", "=", "posted"),
            ("date", "<=", self.date),
        ]

    def _deposit_in_transit(self):
        """Receipts in the books, not yet on the bank statement (debit side)."""
        self.ensure_one()
        AML = self.env["account.move.line"]
        domain = self._base_ml_domain() + [
            ("balance", ">", 0),
            "|",
            ("statement_line_date", "=", False),
            ("statement_line_date", ">", self.date),
        ]
        # exclude the statement lines themselves (they are handled by A4/A6)
        domain += [("move_id.statement_line_id", "=", False)]
        rows = []
        for ml in AML.search(domain, order="date, id"):
            fc, comp = self._amounts(ml)
            rows.append(
                {
                    "reference": ml.ref or ml.name or ml.move_id.name or "",
                    "amount": comp,
                    "amount_fc": fc,
                    "date": ml.date,
                    "remark": ml.payment_id and "PAYMENTS" or "RECEIPTS",
                    "source_model": "account.move.line",
                    "source_res_id": ml.id,
                }
            )
        # Uncleared receipts waiting in the Outstanding Receipts account(s).
        rows += self._uncleared_receipts()
        return rows

    def _check_outstanding(self):
        """Checks/payments issued, not yet cleared by the bank (credit side)."""
        self.ensure_one()
        AML = self.env["account.move.line"]
        domain = self._base_ml_domain() + [
            ("balance", "<", 0),
            "|",
            ("statement_line_date", "=", False),
            ("statement_line_date", ">", self.date),
        ]
        domain += [("move_id.statement_line_id", "=", False)]
        rows = []
        for ml in AML.search(domain, order="date, id"):
            fc, comp = self._amounts(ml)
            rows.append(
                {
                    "reference": ml.ref or ml.name or ml.move_id.name or "",
                    "amount": -comp,  # show as positive deducted amount
                    "amount_fc": -fc,
                    "date": ml.date,
                    "remark": "PAYMENTS",
                    "source_model": "account.move.line",
                    "source_res_id": ml.id,
                }
            )
        return rows

    # ------------------------------------------------------------------
    # Uncleared payments / receipts (Odoo 18 outstanding accounts)
    # ------------------------------------------------------------------
    def _get_outstanding_accounts(self):
        """Outstanding Receipts / Payments accounts used by this journal.

        Uses Odoo's own helpers, which fall back to the company default
        account when a payment method line has no account of its own, plus
        any account set directly on the method lines. The bank account
        itself is never treated as an outstanding account."""
        self.ensure_one()
        journal = self.journal_id
        Account = self.env["account.account"]
        account_ids = set()
        for getter in (
            "_get_journal_inbound_outstanding_payment_accounts",
            "_get_journal_outbound_outstanding_payment_accounts",
        ):
            if hasattr(journal, getter):
                try:
                    account_ids.update(
                        a.id for a in getattr(journal, getter)() if a.id
                    )
                except Exception:
                    pass
        method_lines = (
            journal.inbound_payment_method_line_ids
            | journal.outbound_payment_method_line_ids
        )
        account_ids.update(
            a.id for a in method_lines.mapped("payment_account_id") if a.id
        )
        account_ids.discard(journal.default_account_id.id)
        return Account.browse(list(account_ids))

    def _outstanding_lines(self):
        """Unreconciled journal items of THIS journal sitting in the
        outstanding accounts up to the as-of date: payments and receipts
        recorded in the books but not yet matched to a bank statement line.
        Filtered on journal_id because an outstanding account may be shared
        by several bank journals."""
        self.ensure_one()
        accounts = self._get_outstanding_accounts()
        if not accounts:
            return self.env["account.move.line"]
        return self.env["account.move.line"].search(
            [
                ("account_id", "in", accounts.ids),
                ("journal_id", "=", self.journal_id.id),
                ("parent_state", "=", "posted"),
                ("date", "<=", self.date),
                ("reconciled", "=", False),
                ("move_id.statement_line_id", "=", False),
            ],
            order="date, id",
        )

    def _outstanding_row(self, ml, remark):
        """Report row for an outstanding line, using its open (residual)
        amount so partially cleared items show only what is left."""
        comp = ml.amount_residual
        fc = ml.amount_residual_currency or comp
        if not self.foreign_currency:
            fc = comp
        return {
            "reference": ml.move_id.name or ml.ref or ml.name or "",
            "amount": abs(comp),
            "amount_fc": abs(fc),
            "date": ml.date,
            "remark": remark,
            "source_model": "account.move.line",
            "source_res_id": ml.id,
        }

    def _uncleared_receipts(self):
        """Receipts in the books (debit in Outstanding Receipts), not yet
        on the bank statement. Reported under Deposit in Transit."""
        self.ensure_one()
        return [
            self._outstanding_row(ml, "RECEIPTS")
            for ml in self._outstanding_lines()
            if ml.amount_residual > 0
        ]

    def _payment_not_in_bank(self):
        """Payments in the books (credit in Outstanding Payments), not yet
        on the bank statement."""
        self.ensure_one()
        return [
            self._outstanding_row(ml, "PAYMENTS")
            for ml in self._outstanding_lines()
            if ml.amount_residual < 0
        ]

    def _statement_line_domain(self):
        return [
            ("journal_id", "=", self.journal_id.id),
            ("date", "<=", self.date),
            ("is_reconciled", "=", False),
        ]

    def _deposit_not_in_gl(self):
        """Bank statement lines (credits) not yet reconciled into the GL."""
        self.ensure_one()
        SL = self.env["account.bank.statement.line"]
        rows = []
        domain = self._statement_line_domain() + [("amount", ">", 0)]
        for sl in SL.search(domain, order="date, id"):
            fc, comp = self._amounts(sl, is_statement_line=True)
            rows.append(
                {
                    "reference": sl.payment_ref or sl.ref or sl.name or "",
                    "amount": comp,
                    "amount_fc": fc,
                    "date": sl.date,
                    "remark": "",
                    "source_model": "account.bank.statement.line",
                    "source_res_id": sl.id,
                }
            )
        return rows


    def _payment_not_in_gl(self):
        """Bank statement lines (debits) not yet reconciled into the GL."""
        self.ensure_one()
        SL = self.env["account.bank.statement.line"]
        rows = []
        domain = self._statement_line_domain() + [("amount", "<", 0)]
        for sl in SL.search(domain, order="date, id"):
            fc, comp = self._amounts(sl, is_statement_line=True)
            rows.append(
                {
                    "reference": sl.payment_ref or sl.ref or sl.name or "",
                    "amount": -comp,
                    "amount_fc": -fc,
                    "date": sl.date,
                    "remark": "",
                    "source_model": "account.bank.statement.line",
                    "source_res_id": sl.id,
                }
            )
        return rows


    # ------------------------------------------------------------------
    # Book balance
    # ------------------------------------------------------------------
    def _get_book_balance(self):
        self.ensure_one()
        account = self._get_bank_account()
        self.env.cr.execute(
            """
            SELECT COALESCE(sum(balance), 0.0)
            FROM account_move_line
            WHERE account_id = %s AND date <= %s AND parent_state = 'posted'
            """,
            (account.id, self.date),
        )
        return self.env.cr.fetchone()[0] or 0.0

    # ------------------------------------------------------------------
    # Full data assembly for both reports
    # ------------------------------------------------------------------
    def _sum(self, rows, key="amount"):
        return sum(r[key] for r in rows)

    # ------------------------------------------------------------------
    # Monetary format helper (mirrors the tbip_monetary_formatter logic)
    # ------------------------------------------------------------------
    def format_amount(self, amount):
        """Format a number per the selected monetary_format:
        default (as-is), k (thousands), m (millions), b (billions).
        Public so it can be called from the QWeb PDF template."""
        self.ensure_one()
        divisors = {
            "default": (1.0, ""),
            "k": (1000.0, "K"),
            "m": (1000000.0, "M"),
            "b": (1000000000.0, "B"),
        }
        divisor, suffix = divisors.get(
            self.monetary_format or "default", (1.0, "")
        )
        value = (amount or 0.0) / divisor
        return "{:,.2f}{}".format(value, suffix)

    def get_report_data(self):
        """Return the full structured data used by both XLSX and PDF."""
        self.ensure_one()
        deposit_in_transit = self._deposit_in_transit()
        check_outstanding = self._check_outstanding()
        payment_not_in_bank = self._payment_not_in_bank()
        deposit_not_in_gl = self._deposit_not_in_gl()
        payment_not_in_gl = self._payment_not_in_gl()

        bank_balance = self._get_bank_balance()
        book_balance = self._get_book_balance()

        # Bank side
        deposit_in_transit_total = self._sum(deposit_in_transit)
        check_outstanding_total = self._sum(check_outstanding)
        payment_not_in_bank_total = self._sum(payment_not_in_bank)
        bank_add_subtotal = deposit_in_transit_total
        bank_deduct_subtotal = check_outstanding_total + payment_not_in_bank_total
        bank_net = bank_add_subtotal - bank_deduct_subtotal
        bank_adjusted = bank_balance + bank_net

        # Book side
        deposit_not_in_gl_total = self._sum(deposit_not_in_gl)
        payment_not_in_gl_total = self._sum(payment_not_in_gl)
        # "Amount to be Cleared" = payments/receipts recorded in the books but
        # held in the Outstanding Receipts/Payments accounts, not in the bank
        # G/L account. Receipts add, payments deduct. Only these items are
        # carried over: Deposit in Transit / Check Outstanding entries posted
        # directly on the bank account are already inside Book Balance, so
        # carrying them over again would double count them.
        uncleared_receipts_total = self._sum(self._uncleared_receipts())
        amount_to_be_cleared = (
            uncleared_receipts_total - payment_not_in_bank_total
        )
        book_add_subtotal = amount_to_be_cleared + deposit_not_in_gl_total
        book_deduct_subtotal = payment_not_in_gl_total
        book_net = book_add_subtotal - book_deduct_subtotal
        book_adjusted = book_balance + book_net

        # Build the dynamic list of sections to render. Each entry is included
        # only if the user selected it, and (when only_with_records is on) only
        # if it actually has rows.
        section_defs = [
            ("deposit_in_transit", "Deposit in Transit", self.show_deposit_in_transit, deposit_in_transit),
            ("check_outstanding", "Check Outstanding", self.show_check_outstanding, check_outstanding),
            ("payment_not_in_bank", "Payment not recorded in Bank St.", self.show_payment_not_in_bank, payment_not_in_bank),
            ("deposit_not_in_gl", "Deposit not recorded in G/L", self.show_deposit_not_in_gl, deposit_not_in_gl),
            ("payment_not_in_gl", "Payment not recorded in G/L", self.show_payment_not_in_gl, payment_not_in_gl),
        ]
        sections = []
        for code, title, selected, rows in section_defs:
            if not selected:
                continue
            if self.only_with_records and not rows:
                continue
            sections.append(
                {
                    "code": code,
                    "title": title,
                    "rows": rows,
                    "total": self._sum(rows),
                    "total_fc": self._sum(rows, key="amount_fc"),
                }
            )

        return {
            "wizard": self,
            "date": self.date,
            "journal": self.journal_id,
            "account": self._get_bank_account(),
            "company": self.company_id,
            "foreign_currency": self.foreign_currency,
            "currency": self.company_currency_id,
            "report_currency": (
                self.journal_id.currency_id or self.company_currency_id
            ),
            "fmt": self.format_amount,
            "prepared_by": self.env.context.get(
                "recon_prepared_by"
            ) or self.env.user.name,
            "approved_by": self.env.context.get("recon_approved_by") or "",
            "acc_number": (
                self.journal_id.bank_account_id.acc_number
                if self.journal_id.bank_account_id
                else ""
            ),
            "foreign_currency_id": self.journal_id.currency_id
            or self.company_currency_id,
            "bank_balance": bank_balance,
            "book_balance": book_balance,
            "deposit_in_transit": deposit_in_transit,
            "check_outstanding": check_outstanding,
            "payment_not_in_bank": payment_not_in_bank,
            "deposit_not_in_gl": deposit_not_in_gl,
            "payment_not_in_gl": payment_not_in_gl,
            "deposit_in_transit_total": deposit_in_transit_total,
            "check_outstanding_total": check_outstanding_total,
            "payment_not_in_bank_total": payment_not_in_bank_total,
            "deposit_not_in_gl_total": deposit_not_in_gl_total,
            "payment_not_in_gl_total": payment_not_in_gl_total,
            "bank_add_subtotal": bank_add_subtotal,
            "bank_deduct_subtotal": bank_deduct_subtotal,
            "bank_net": bank_net,
            "bank_adjusted": bank_adjusted,
            "amount_to_be_cleared": amount_to_be_cleared,
            "book_add_subtotal": book_add_subtotal,
            "book_deduct_subtotal": book_deduct_subtotal,
            "book_net": book_net,
            "book_adjusted": book_adjusted,
            "difference": bank_adjusted - book_adjusted,
            "show_summary": self.show_summary,
            "sections": sections,
        }

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref(
            "tbip_account_bank_reconciliation_report.action_report_bank_reconciliation_pdf"
        ).report_action(self)

    def action_print_and_review(self):
        """Generate the PDF, freeze a snapshot into a review record, and open
        that review record."""
        self.ensure_one()
        data = self.get_report_data()

        prepared_by = self.env.user
        # Render the PDF with the preparer name baked in.
        report = self.env.ref(
            "tbip_account_bank_reconciliation_report.action_report_bank_reconciliation_pdf"
        )
        pdf_content, _ = self.env["ir.actions.report"].with_context(
            recon_prepared_by=prepared_by.name
        )._render_qweb_pdf(report.report_name, res_ids=self.ids)
        filename = "Bank_Reconciliation_%s.pdf" % (self.date or "")

        # Build the frozen reconciliation-section lines.
        section_meta = [
            ("deposit_in_transit", "Deposit in Transit"),
            ("check_outstanding", "Check Outstanding"),
            ("payment_not_in_bank", "Payment not recorded in Bank St."),
            ("deposit_not_in_gl", "Deposit not recorded in G/L"),
            ("payment_not_in_gl", "Payment not recorded in G/L"),
        ]
        line_vals = []
        for code, label in section_meta:
            for row in data[code]:
                line_vals.append(
                    (0, 0, {
                        "category": code,
                        "category_label": label,
                        "reference": row.get("reference"),
                        "amount": row.get("amount"),
                        "amount_fc": row.get("amount_fc"),
                        "date": row.get("date"),
                        "remark": row.get("remark"),
                        "source_model": row.get("source_model"),
                        "source_res_id": row.get("source_res_id"),
                    })
                )

        review = self.env["bank.reconciliation.review"].create({
            "name": self.env["ir.sequence"].next_by_code(
                "bank.reconciliation.review"
            ) or "Review",
            "date": self.date,
            "journal_id": self.journal_id.id,
            "company_id": self.company_id.id,
            "foreign_currency": self.foreign_currency,
            "monetary_format": self.monetary_format,
            "prepared_by_id": prepared_by.id,
            "pdf_file": base64.b64encode(pdf_content),
            "pdf_filename": filename,
            "bank_balance": data["bank_balance"],
            "book_balance": data["book_balance"],
            "deposit_in_transit_total": data["deposit_in_transit_total"],
            "check_outstanding_total": data["check_outstanding_total"],
            "payment_not_in_bank_total": data["payment_not_in_bank_total"],
            "deposit_not_in_gl_total": data["deposit_not_in_gl_total"],
            "payment_not_in_gl_total": data["payment_not_in_gl_total"],
            "amount_to_be_cleared": data["amount_to_be_cleared"],
            "bank_adjusted": data["bank_adjusted"],
            "book_adjusted": data["book_adjusted"],
            "difference": data["difference"],
            "line_ids": line_vals,
        })

        return {
            "type": "ir.actions.act_window",
            "name": "Bank Reconciliation Review",
            "res_model": "bank.reconciliation.review",
            "res_id": review.id,
            "view_mode": "form",
            "target": "current",
        }