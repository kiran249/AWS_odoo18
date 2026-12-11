import logging

from odoo import models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def write(self, vals):
       
        res = super().write(vals)
        if self.env.context.get("skip_guarantee_recovery"):
            return res
        self._trigger_guarantee_recovery_invoices()
        return res

    def _trigger_guarantee_recovery_invoices(self):
        payments = self.filtered(lambda p: p.payment_type == "outbound" and p.move_id)
        if not payments:
            return
        lines = payments.move_id.line_ids
        moves = lines.matched_credit_ids.credit_move_id.move_id | lines.matched_debit_ids.debit_move_id.move_id
        bills = moves.filtered(
            lambda b: b.move_type == "in_invoice"
            and b.state == "posted"
            and b.government_guarantee_id
            and b.bill_type_id.bill_type == "contingent_liability_bill")
        for bill in bills:
            try:
                with self.env.cr.savepoint():
                    bill.with_context(skip_guarantee_recovery=True)._create_guarantee_recovery_invoices()
            except Exception:
                _logger.exception(
                    "Recovery invoice creation failed for bill %s", bill.display_name)

    def _check_and_cancel_recovery_invoices(self):
        invoices = self.env["account.move"].search([
            ("source_payment_id", "in", self.ids),
            ("state", "!=", "cancel"),
        ])
        if not invoices:
            return
        posted = invoices.filtered(lambda m: m.state == "posted")
        if posted:
            raise UserError(_(
                "Recovery invoice(s) %s were already posted for this payment. "
                "Cancel or credit them first.", ", ".join(posted.mapped("name"))))
        invoices.filtered(lambda m: m.state == "draft").button_cancel()

    def action_cancel(self):
        self._check_and_cancel_recovery_invoices()
        return super().action_cancel()

    def action_draft(self):
        self._check_and_cancel_recovery_invoices()
        return super().action_draft()