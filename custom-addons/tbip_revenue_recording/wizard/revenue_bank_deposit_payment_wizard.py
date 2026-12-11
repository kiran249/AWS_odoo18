from odoo import api, fields, models, _
from odoo.exceptions import UserError


class RevenueBankDepositPaymentWizard(models.TransientModel):
    _name = "revenue.bank.deposit.payment.wizard"
    _description = "Bank Deposit Amount"

    deposit_id = fields.Many2one("revenue.bank.deposit", string="Deposit")
    deposit_type = fields.Selection(related="deposit_id.deposit_type")
    receipt_ids = fields.Many2many(related="deposit_id.receipt_ids")
    currency_id = fields.Many2one(related="deposit_id.currency_id")
    bank_journal_id = fields.Many2one(related="deposit_id.bank_journal_id")

    amount_total = fields.Monetary(related="deposit_id.amount_total", string="Deposit Amount")
    amount_paid = fields.Monetary(related="deposit_id.amount_paid", string="Already Deposited")
    amount_remaining = fields.Monetary(related="deposit_id.amount_remaining", string="Remaining")

    payment_date = fields.Date(string="Date", default=fields.Date.context_today)
    amount = fields.Monetary(string="Amount to Deposit")
    remaining_after = fields.Monetary(string="Remaining After Deposit",
                                      compute="_compute_remaining_after")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        deposit = self.env["revenue.bank.deposit"].browse(res.get("deposit_id"))
        if deposit:
            res["amount"] = deposit.amount_remaining
        return res

    @api.depends("amount", "amount_remaining")
    def _compute_remaining_after(self):
        for wiz in self:
            wiz.remaining_after = wiz.amount_remaining - wiz.amount

    def _check_payment(self):
        self.ensure_one()
        dep = self.deposit_id
        cur = dep.currency_id

        if not dep:
            raise UserError(_("No deposit selected."))
        # CHANGED: cash only - cheques are posted per cheque when cleared
        if dep.deposit_type != "cash":
            raise UserError(_("Only cash deposits use Deposit Amount."))
        if dep.state != "approved":
            raise UserError(_("Only approved deposits can be deposited."))
        if dep.deposit_status == "deposited":
            raise UserError(_("Deposit %s is already fully deposited.") % dep.name)
        if not self.payment_date:
            raise UserError(_("Please enter the Date."))
        if cur.compare_amounts(self.amount, 0) <= 0:
            raise UserError(_("Amount must be greater than zero."))
        if cur.compare_amounts(self.amount, dep.amount_remaining) > 0:
            raise UserError(_("Amount cannot be more than the remaining balance (%s).")
                            % dep.amount_remaining)

        dep._validate_deposit()

    def action_confirm(self):
        self.ensure_one()
        self._check_payment()
        dep = self.deposit_id

        # One entry for all receipts: Dr Bank / Cr Cash
        move = self.env["account.move"].create(
            dep._prepare_move_vals(self.amount, self.payment_date, dep.name))
        move.action_post()

        dep.sudo().write({
            "amount_paid": dep.amount_paid + self.amount,
            "move_ids": [(4, move.id)],
        })

        # CHANGED: no cheque move_id here
        dep.receipt_ids.write({
            "deposit_id": dep.id,
            "deposit_journal_id": dep.bank_journal_id.id,
        })

        dep.message_post(body=_("Deposited %s for %s receipt(s) (%s). Remaining: %s.")
                         % (self.amount, len(dep.receipt_ids), move.name, dep.amount_remaining))
        return {"type": "ir.actions.act_window_close"}