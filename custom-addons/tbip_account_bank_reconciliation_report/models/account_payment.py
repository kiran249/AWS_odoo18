from odoo import models, api, _
from odoo.exceptions import UserError


class AccountPayment(models.Model):
    _inherit = "account.payment"

    _BILL_FIELD = "bill_id"

    # ------------------------------------------------------------------
    # prefill amount/partner from the selected bill
    # ------------------------------------------------------------------
    @api.onchange(_BILL_FIELD)
    def _onchange_bill_id_prefill(self):
        bill = self._get_selected_bill()
        if bill:
            if not self.partner_id:
                self.partner_id = bill.partner_id
            if bill.amount_residual:
                # amount_residual is signed; payment amount is entered positive
                self.amount = abs(bill.amount_residual)

    # ------------------------------------------------------------------
    # Post -> then reconcile with the selected bill
    # ------------------------------------------------------------------
    def action_post(self):
        res = super().action_post()
        for payment in self:
            bill = payment._get_selected_bill()
            if bill:
                payment._reconcile_with_selected_bill(bill)
        return res

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_selected_bill(self):
        """Return the account.move selected in the existing bill_id field
        (whatever its technical name is), or empty recordset."""
        self.ensure_one()
        field_name = self._BILL_FIELD
        if field_name not in self._fields:
            return self.env["account.move"]
        value = self[field_name]
        # supports Many2one (a bill) or Many2many/One2many (first open bill)
        if not value:
            return self.env["account.move"]
        # if it's a collection, keep only posted invoices/bills
        bills = value.filtered(
            lambda m: m._name == "account.move"
            and m.move_type in ("in_invoice", "out_invoice", "in_refund", "out_refund")
            and m.state == "posted"
        )
        return bills[:1] if bills else self.env["account.move"]

    def _get_open_reconcilable_lines(self, move):
        """Open, unreconciled payable/receivable line(s) of a move."""
        return move.line_ids.filtered(
            lambda l: l.account_id.account_type in ("liability_payable", "asset_receivable")
            and l.account_id.reconcile
            and not l.reconciled
            and not l.company_currency_id.is_zero(l.amount_residual)
        )

    def _reconcile_with_selected_bill(self, bill):
        self.ensure_one()

        pay_lines = self._get_open_reconcilable_lines(self.move_id)
        bill_lines = self._get_open_reconcilable_lines(bill)

        if not pay_lines:
            raise UserError(_(
                "Payment %s has no open payable/receivable line to reconcile."
            ) % (self.name or self.id))
        if not bill_lines:
            raise UserError(_(
                "%s has no open payable/receivable line (it may already be paid)."
            ) % (bill.name or bill.id))

        lines = pay_lines | bill_lines

        # Same GL account is mandatory for reconcile()
        if len(lines.account_id) != 1:
            raise UserError(_(
                "Payment and %s are on different accounts (%s); cannot reconcile."
            ) % (bill.name, ", ".join(lines.account_id.mapped("code"))))

        # Same partner (Odoo enforces this on reconcilable accounts)
        partners = lines.mapped("partner_id")
        if len(partners) > 1:
            raise UserError(_(
                "Payment and %s have different partners; cannot reconcile."
            ) % bill.name)

        # Do the reconciliation:
        #  - creates account.partial.reconcile link,
        #  - residual -> 0,
        #  - bill.payment_state recomputes to 'in_payment' automatically.
        lines.reconcile()
