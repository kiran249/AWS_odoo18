
from odoo import fields, models
from odoo.exceptions import UserError
import base64


class BankReconciliationReview(models.Model):
    _name = "bank.reconciliation.review"
    _description = "Bank Reconciliation Review"
    _order = "create_date desc"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string="Reference",
        required=True,
        readonly=True,
        default="New",
        copy=False,
    )
    # --- context (frozen) ---
    date = fields.Date(string="As of Date", readonly=True)
    journal_id = fields.Many2one(
        "account.journal", string="Journal", readonly=True
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        default=lambda self: self.env.company,
    )
    company_currency_id = fields.Many2one(
        related="company_id.currency_id", readonly=True
    )
    foreign_currency = fields.Boolean(
        string="Foreign Currency", readonly=True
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
        readonly=True,
        copy=False,
    )

    # --- attached PDF ---
    pdf_file = fields.Binary(string="Report PDF", readonly=True, attachment=True)
    pdf_filename = fields.Char(string="PDF Filename", readonly=True)

    prepared_by_id = fields.Many2one(
        "res.users",
        string="Prepared By",
        readonly=True,
        copy=False,
        help="User who generated this reconciliation report.",
    )
    approved_by_id = fields.Many2one(
        "res.users",
        string="Approved By",
        readonly=True,
        copy=False,
        help="Reviewer who approved this reconciliation report.",
    )

    # --- frozen summary figures ---
    bank_balance = fields.Monetary(
        readonly=True, currency_field="company_currency_id"
    )
    book_balance = fields.Monetary(
        readonly=True, currency_field="company_currency_id"
    )
    deposit_in_transit_total = fields.Monetary(
        string="Deposit in Transit Total", readonly=True,
        currency_field="company_currency_id",
    )
    check_outstanding_total = fields.Monetary(
        string="Check Outstanding Total", readonly=True,
        currency_field="company_currency_id",
    )
    payment_not_in_bank_total = fields.Monetary(
        string="Payment not in Bank St. Total", readonly=True,
        currency_field="company_currency_id",
    )
    deposit_not_in_gl_total = fields.Monetary(
        string="Deposit not in G/L Total", readonly=True,
        currency_field="company_currency_id",
    )
    payment_not_in_gl_total = fields.Monetary(
        string="Payment not in G/L Total", readonly=True,
        currency_field="company_currency_id",
    )
    amount_to_be_cleared = fields.Monetary(
        readonly=True, currency_field="company_currency_id"
    )
    bank_adjusted = fields.Monetary(
        string="Bank Adjusted Balance", readonly=True,
        currency_field="company_currency_id",
    )
    book_adjusted = fields.Monetary(
        string="Book Adjusted Balance", readonly=True,
        currency_field="company_currency_id",
    )
    difference = fields.Monetary(
        string="Difference (should be 0.00)", readonly=True,
        currency_field="company_currency_id",
    )
    correction_deposits_total = fields.Monetary(
        string="Correction for Deposits Total", readonly=True,
        currency_field="company_currency_id",
    )
    correction_payments_total = fields.Monetary(
        string="Correction in Payments Total", readonly=True,
        currency_field="company_currency_id",
    )

    # --- frozen section detail lines ---
    line_ids = fields.One2many(
        "bank.reconciliation.review.line", "review_id",
        string="Section Lines", readonly=True,
    )

    def _action_open_section(self, category):
        """Open the frozen snapshot lines for one section in a list view."""
        self.ensure_one()
        labels = dict(
            self.env["bank.reconciliation.review.line"]
            ._fields["category"].selection
        )
        return {
            "type": "ir.actions.act_window",
            "name": labels.get(category, category),
            "res_model": "bank.reconciliation.review.line",
            "view_mode": "list,form",
            "domain": [
                ("review_id", "=", self.id),
                ("category", "=", category),
            ],
            "context": {"create": False, "edit": False},
            "target": "current",
        }

    # One button method per section (so buttons can call them directly)
    def action_open_deposit_in_transit(self):
        return self._action_open_section("deposit_in_transit")

    def action_open_check_outstanding(self):
        return self._action_open_section("check_outstanding")

    def action_open_payment_not_in_bank(self):
        return self._action_open_section("payment_not_in_bank")

    def action_open_deposit_not_in_gl(self):
        return self._action_open_section("deposit_not_in_gl")

    def action_open_payment_not_in_gl(self):
        return self._action_open_section("payment_not_in_gl")

    # === RECONCILED CONFIRMATION (post-approval) ===
    # A Confirm button becomes visible once the review is approved (the approved
    # flag is set by the tier-validation module, without changing this module's
    # logic). Clicking Confirm stamps the reconciled payments/bills.

    approved = fields.Boolean(
        string="Approved",
        default=False,
        copy=False,
        help="Set to True when the tier-validation approval completes. Drives "
        "visibility of the Confirm button.",
    )
    reconciled_confirmed = fields.Boolean(
        string="Reconciliation Confirmed",
        default=False,
        copy=False,
        readonly=True,
    )
    reconciled_confirmed_date = fields.Datetime(
        string="Confirmed On", readonly=True, copy=False
    )

    def action_confirm_reconciled(self):
        """Confirm: stamps the reconciled payments and their bills/invoices as
        reviewed, as of the report date. Only proceeds for zero-difference
        reviews. Considered approved if the 'approved' flag is set OR the tier
        validation has completed (state approved / all tier reviews approved),
        so it works both from the manual button and from the tier's post-approve
        server action (where the flag may not be committed yet)."""
        for review in self:
            is_approved = review.approved or review.state == "approved"
            if not is_approved and "review_ids" in review._fields:
                reviews = review.review_ids
                if reviews and all(
                    r.status == "approved" for r in reviews
                ):
                    is_approved = True
            if not is_approved:
                raise UserError(
                    "This review must be approved before it can be confirmed."
                )
            if review.company_currency_id.compare_amounts(
                review.difference, 0.0
            ) != 0:
                raise UserError(
                    "The report does not reconcile (difference is not 0.00); "
                    "it cannot be confirmed."
                )
            review._apply_reconciled_stamp()
            review.write({
                "state": "approved",
                "approved": True,
                "approved_by_id": self.env.user.id,
                "reconciled_confirmed": True,
                "reconciled_confirmed_date": fields.Datetime.now(),
            })
            # Regenerate the stored PDF with 'Approved by' now filled in.
            review._regenerate_pdf()
        return True

    def _regenerate_pdf(self):
        """Re-render the report PDF with the current Prepared By / Approved By
        and replace the stored pdf_file, so the review always holds the latest
        signed version."""
        for review in self:
            # Build a transient wizard mirroring this review's parameters, so
            # the existing report template can render from it.
            wizard = self.env["bank.reconciliation.report.wizard"].create({
                "date": review.date,
                "journal_id": review.journal_id.id,
                "company_id": review.company_id.id,
                "foreign_currency": review.foreign_currency,
                "monetary_format": review.monetary_format,
                "bank_balance": review.bank_balance,
            })
            report = self.env.ref(
                "tbip_account_bank_reconciliation_report."
                "action_report_bank_reconciliation_pdf"
            )
            pdf_content, _ = self.env["ir.actions.report"].with_context(
                recon_prepared_by=(
                    review.prepared_by_id.name or ""
                ),
                recon_approved_by=(
                    review.approved_by_id.name or ""
                ),
            )._render_qweb_pdf(report.report_name, res_ids=wizard.ids)
            review.write({
                "pdf_file": base64.b64encode(pdf_content),
                "pdf_filename": "Bank_Reconciliation_%s.pdf" % (
                    review.date or ""
                ),
            })
        return True

    def _reconciled_payments_and_moves(self, include_statement_entries=True):
        """Return (payments, moves) to stamp as 'Reconciliation Reviewed'.

        Starts from the BANK side: only what has actually cleared on this
        journal's bank statement lines dated on or before the as-of date.

          * payments matched to those statement lines,
          * bills/invoices settled by those payments, or matched directly
            to a statement line (no account.payment in between),
          * optionally the statement-line journal entries themselves
            (bank charges, interest, direct receipts/payments).

        Excluded:
          * items the frozen report listed as un-cleared (Payment not in
            Bank St., Payment/Deposit not in G/L, etc.), so a line that was
            reconciled only after the report was made is not stamped,
          * bills that are not fully settled (partial payments),
          * records already stamped by an earlier review, so they keep
            their original review and as-of date.
        """
        self.ensure_one()
        Payment = self.env["account.payment"]
        Move = self.env["account.move"]
        if not self.journal_id or not self.date:
            return Payment, Move

        # Items the frozen snapshot reported as NOT cleared at report time.
        snapshot = self.line_ids
        excluded_st_ids = set(snapshot.filtered(
            lambda l: l.source_model == "account.bank.statement.line"
        ).mapped("source_res_id"))
        excluded_aml_ids = snapshot.filtered(
            lambda l: l.source_model == "account.move.line"
        ).mapped("source_res_id")
        excluded_moves = self.env["account.move.line"].browse(
            excluded_aml_ids
        ).exists().move_id

        # 1) Bank statement lines cleared up to the as-of date.
        st_lines = self.env["account.bank.statement.line"].search([
            ("journal_id", "=", self.journal_id.id),
            ("date", "<=", self.date),
            ("is_reconciled", "=", True),
            ("move_id.state", "=", "posted"),
        ]).filtered(lambda s: s.id not in excluded_st_ids)
        if not st_lines:
            return Payment, Move

        st_moves = st_lines.move_id
        st_amls = st_moves.line_ids

        # 2) Journal entries matched against those statement lines.
        matched_moves = (
            st_amls.matched_debit_ids.debit_move_id
            | st_amls.matched_credit_ids.credit_move_id
        ).move_id - st_moves - excluded_moves

        # 3) Payments behind those matched entries.
        payments = Payment.search([
            ("move_id", "in", matched_moves.ids),
        ])

        # 4) Bills/invoices settled by those payments, plus any bill/invoice
        #    matched directly to a statement line.
        pay_amls = payments.move_id.line_ids
        bill_candidates = matched_moves | (
            pay_amls.matched_debit_ids.debit_move_id
            | pay_amls.matched_credit_ids.credit_move_id
        ).move_id
        moves = bill_candidates.filtered(
            lambda m: m.state == "posted"
            and m.is_invoice(include_receipts=True)
            and m.payment_state in ("paid", "in_payment", "reversed")
        )

        # 5) Optionally the bank statement entries themselves.
        if include_statement_entries:
            moves |= st_moves

        # 6) Never re-stamp records covered by an earlier review.
        payments = payments.filtered(lambda p: not p.reconciliation_reviewed)
        moves = moves.filtered(lambda m: not m.reconciliation_reviewed)
        return payments, moves

    def _apply_reconciled_stamp(self):
        """Stamp the reconciled payments and their bills/invoices with a
        'Reconciliation Reviewed' marker as of the report date. Does NOT touch
        Odoo's own reconciliation."""
        for review in self:
            payments, moves = review._reconciled_payments_and_moves()
            stamp = {
                "reconciliation_reviewed": True,
                "reconciliation_reviewed_date": review.date,
                "reconciliation_review_id": review.id,
            }
            if payments:
                payments.sudo().write(stamp)
            if moves:
                moves.sudo().write(stamp)
            # Bank charge / interest journal entries have no bill or invoice,
            # so they are stamped in a separate step that only builds on the
            # statement entries stamped above.
            charges = review._reconciled_bank_charge_moves()
            if charges:
                charges.sudo().write(stamp)
        return True

    def _reconciled_bank_charge_moves(self):
        """Return the bank charge / interest journal entries to stamp.

        Only entries flagged ``is_bank_charge`` (created from the dashboard
        'Bank Charges & Interest' action) that are posted, not yet stamped,
        and reconciled against a bank statement entry that THIS review has
        just stamped. Must run after the payments/moves stamp above.
        """
        self.ensure_one()
        Move = self.env["account.move"].sudo()
        st_moves = Move.search([
            ("reconciliation_review_id", "=", self.id),
            ("statement_line_id", "!=", False),
        ])
        if not st_moves:
            return Move
        amls = st_moves.line_ids
        matched = (
            amls.matched_debit_ids.debit_move_id
            | amls.matched_credit_ids.credit_move_id
        ).move_id - st_moves
        return matched.filtered(
            lambda m: m.is_bank_charge
            and m.state == "posted"
            and not m.reconciliation_reviewed
        )


class BankReconciliationReviewLine(models.Model):
    _name = "bank.reconciliation.review.line"
    _description = "Bank Reconciliation Review - Section Line (frozen snapshot)"
    _order = "category, date, id"

    review_id = fields.Many2one(
        "bank.reconciliation.review",
        string="Review",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    category = fields.Selection(
        [
            ("deposit_in_transit", "Deposit in Transit"),
            ("check_outstanding", "Check Outstanding"),
            ("payment_not_in_bank", "Payment not recorded in Bank St."),
            ("deposit_not_in_gl", "Deposit not recorded in G/L"),
            ("payment_not_in_gl", "Payment not recorded in G/L"),
        ],
        string="Section",
        readonly=True,
        index=True,
    )
    category_label = fields.Char(string="Section Name", readonly=True)
    reference = fields.Char(string="Reference", readonly=True)
    amount = fields.Monetary(
        string="Amount", readonly=True,
        currency_field="company_currency_id",
    )
    amount_fc = fields.Monetary(
        string="Amount (FC)", readonly=True,
        currency_field="company_currency_id",
    )
    date = fields.Date(string="Date", readonly=True)
    remark = fields.Char(string="Remark", readonly=True)
    company_currency_id = fields.Many2one(
        related="review_id.company_currency_id", readonly=True
    )

    # Link back to the real source record for drill-down.
    source_model = fields.Char(string="Source Model", readonly=True)
    source_res_id = fields.Integer(string="Source Record ID", readonly=True)

    def action_open_source(self):
        """Open the real underlying record in a minimal, safe form view.

        We deliberately open a small custom form (defined in this module) rather
        than the model's default form, so that broken fields injected onto the
        default account.move / statement-line form by other modules cannot break
        rendering. The record stays editable where Odoo allows.
        """
        self.ensure_one()
        if not self.source_model or not self.source_res_id:
            return False
        model = self.source_model
        res_id = self.source_res_id

        if model == "account.move.line":
            line = self.env["account.move.line"].browse(res_id).exists()
            if not line:
                return False
            return {
                "type": "ir.actions.act_window",
                "name": "Journal Entry",
                "res_model": "account.move",
                "res_id": line.move_id.id,
                "view_mode": "form",
                "views": [
                    (
                        self.env.ref(
                            "tbip_account_bank_reconciliation_report."
                            "view_source_move_form_safe"
                        ).id,
                        "form",
                    )
                ],
                "target": "current",
                "context": {},
            }
        return {
            "type": "ir.actions.act_window",
            "name": "Bank Statement Line",
            "res_model": model,
            "res_id": res_id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "tbip_account_bank_reconciliation_report."
                        "view_source_statement_line_form_safe"
                    ).id,
                    "form",
                )
            ],
            "target": "current",
            "context": {},
        }