# Copyright 2026
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def action_create_bank_charge(self):
        """Open a new Journal Entry in this bank journal, pre-set to create a
        bank charge / interest entry. Opened from the bank journal dashboard
        3-dots menu."""
        self.ensure_one()
        ctx = {
            "default_journal_id": self.id,
            "default_move_type": "entry",
            "default_is_bank_charge": True,
            "search_default_journal_id": self.id,
        }
        # Pre-fill one debit line on the bank account so the user only has to
        # enter the charge/interest amount and its counterpart.
        if self.default_account_id:
            ctx["default_line_ids"] = [
                (0, 0, {
                    "account_id": self.default_account_id.id,
                    "name": "Bank Charges / Interest",
                }),
            ]
        return {
            "type": "ir.actions.act_window",
            "name": "Bank Charges / Interest",
            "res_model": "account.move",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "context": ctx,
        }

    recon_book_balance = fields.Monetary(
        string="Book Balance",
        compute="_compute_recon_balances",
        currency_field="currency_id",
        help="Real-time general-ledger balance of this journal's bank account "
        "(sum of all posted journal items on that account).",
    )
    recon_uncleared = fields.Monetary(
        string="Amount to be Cleared",
        compute="_compute_recon_balances",
        currency_field="currency_id",
        help="Payments and receipts recorded in the books but still waiting "
        "in the Outstanding Receipts/Payments accounts (not yet matched to a "
        "bank statement line). Receipts are positive, payments negative.",
    )
    recon_difference = fields.Monetary(
        string="Reconciliation Difference",
        compute="_compute_recon_balances",
        currency_field="currency_id",
        help="Same difference as the Bank Reconciliation report, as of "
        "today. It should be 0.00 when the account is fully reconciled.",
    )

    def _recon_bank_account(self):
        self.ensure_one()
        return self.default_account_id

    def _compute_recon_balances(self):
        """Run the report's own calculation (as of today) on an in-memory
        wizard, so the reconcile screen and the report always agree."""
        Wizard = self.env["bank.reconciliation.report.wizard"]
        today = fields.Date.context_today(self)
        for journal in self:
            journal.recon_book_balance = 0.0
            journal.recon_uncleared = 0.0
            journal.recon_difference = 0.0
            if not journal._recon_bank_account():
                continue
            try:
                wizard = Wizard.new({
                    "journal_id": journal.id,
                    "company_id": journal.company_id.id,
                    "date": today,
                })
                data = wizard.get_report_data()
            except Exception:
                _logger.exception(
                    "Bank reconciliation figures failed for journal %s",
                    journal.display_name,
                )
                continue
            journal.recon_book_balance = data["book_balance"]
            journal.recon_uncleared = data["amount_to_be_cleared"]
            journal.recon_difference = data["difference"]