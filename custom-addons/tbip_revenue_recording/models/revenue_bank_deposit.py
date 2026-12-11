from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command


class RevenueBankDeposit(models.Model):
    _name = "revenue.bank.deposit"
    _description = "Revenue Bank Deposit"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(string="Deposit Number", copy=False, readonly=True,
                       default=lambda self: _("New"), tracking=True)
    date = fields.Date(string="Deposit Date",
                       default=fields.Date.context_today, tracking=True)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)

    bank_journal_id = fields.Many2one("account.journal", string="Bank", tracking=True)
    bank_account_id = fields.Many2one("res.partner.bank",
                                      related="bank_journal_id.bank_account_id",
                                      string="Bank Account Number", store=True)

    deposit_type = fields.Selection([("cash", "Cash"), ("cheque", "Cheque")],
                                    string="Deposit Type", default="cash", tracking=True)
    currency_id = fields.Many2one("res.currency",
                                  default=lambda self: self.env.company.currency_id)

    # ---- Receipts ----
    receipt_ids = fields.Many2many("revenue.receipt", "revenue_bank_deposit_receipt_rel",
                                   "deposit_id", "receipt_id", string="Receipts", copy=False)
    receipt_count = fields.Integer(compute="_compute_totals", store=True)
    amount_total = fields.Monetary(string="Deposit Amount", compute="_compute_totals",
                                   store=True, tracking=True)

    # ---- Deposit progress ----
    amount_paid = fields.Monetary(string="Amount Deposited", readonly=True, copy=False)
    amount_remaining = fields.Monetary(string="Remaining Amount", compute="_compute_deposit",
                                       store=True)
    deposit_status = fields.Selection(
        [
         ("not_deposited", "Not Deposited"),
         ("partially_deposited", "Partially Deposited"),
         ("deposited", "Deposited"),
         ],
        string="Deposit Status", compute="_compute_deposit", store=True, tracking=True)
    move_ids = fields.Many2many("account.move", "revenue_bank_deposit_move_rel",
                                "deposit_id", "move_id", string="Journal Entries",
                                readonly=True, copy=False)
    move_count = fields.Integer(compute="_compute_deposit")

    state = fields.Selection(
        [("draft", "Draft"),
         ("pending_approval", "Pending Approval"),
         ("approved", "Approved"),
         ("cancelled", "Cancelled")],
        default="draft", tracking=True, copy=False)

    # ---------------------------------------------------------
    # COMPUTE
    # ---------------------------------------------------------
    @api.depends("receipt_ids", "receipt_ids.amount")
    def _compute_totals(self):
        for dep in self:
            dep.receipt_count = len(dep.receipt_ids)
            dep.amount_total = sum(dep.receipt_ids.mapped("amount"))

    @api.depends("amount_total", "amount_paid", "move_ids")
    def _compute_deposit(self):
        for dep in self:
            dep.amount_remaining = dep.amount_total - dep.amount_paid
            dep.move_count = len(dep.move_ids)
            cur = dep.currency_id or dep.company_id.currency_id
            if cur.is_zero(dep.amount_paid):
                dep.deposit_status = "not_deposited"
            elif cur.compare_amounts(dep.amount_paid, dep.amount_total) >= 0:
                dep.deposit_status = "deposited"
            else:
                dep.deposit_status = "partially_deposited"

    # ---------------------------------------------------------
    # ONCHANGE
    # ---------------------------------------------------------
    @api.onchange("deposit_type", "currency_id")
    def _onchange_deposit_type(self):
        self.receipt_ids = self.receipt_ids.filtered(
            lambda r: r.payment_category == self.deposit_type
            and r.currency_id == self.currency_id)

    @api.onchange("receipt_ids")
    def _onchange_receipt_ids(self):
        receipts = self.receipt_ids
        if not receipts:
            return

        # Pre-fill bank if all receipts share the same expected bank
        banks = receipts.mapped("deposit_journal_id")
        if len(banks) == 1 and not self.bank_journal_id:
            self.bank_journal_id = banks

    # ---------------------------------------------------------
    # CONSTRAINTS
    # ---------------------------------------------------------
    @api.constrains("receipt_ids", "deposit_type", "currency_id")
    def _check_receipts(self):
        for dep in self:
            for rec in dep.receipt_ids:
                if rec.source_type != "treasury":
                    raise ValidationError(_("Only Treasury receipts can be deposited (%s).")
                                          % rec.name)
                if rec.payment_category != dep.deposit_type:
                    raise ValidationError(
                        _("Receipt %s is a %s receipt and cannot be added to a %s deposit.")
                        % (rec.name, rec.payment_category, dep.deposit_type))
                if rec.currency_id != dep.currency_id:
                    raise ValidationError(_("Receipt %s must be in %s.")
                                          % (rec.name, dep.currency_id.name))

    @api.constrains("receipt_ids", "state")
    def _check_receipt_not_in_other_deposit(self):
        for dep in self.filtered(lambda d: d.receipt_ids and d.state != "cancelled"):
            other = self.search([
                ("id", "!=", dep.id),
                ("state", "!=", "cancelled"),
                ("receipt_ids", "in", dep.receipt_ids.ids),
            ], limit=1)
            if other:
                dup = dep.receipt_ids & other.receipt_ids
                raise ValidationError(_("Receipt(s) %s already in deposit %s.")
                                      % (", ".join(dup.mapped("name")), other.name))

    # ---------------------------------------------------------
    # CREATE / WRITE / DELETE
    # ---------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("revenue.bank.deposit") or _("New")
        return super().create(vals_list)

    def write(self, vals):
        # NEW: cheque deposit approved -> send cheques to bank (no entry)
        to_send = self.env["revenue.bank.deposit"]
        if vals.get("state") == "approved":
            to_send = self.filtered(
                lambda d: d.deposit_type == "cheque" and d.state != "approved")
        res = super().write(vals)
        for dep in to_send:
            dep._send_cheques_to_bank()
        return res

    def unlink(self):
        if any(dep.state != "draft" for dep in self):
            raise UserError(_("Only draft deposits can be deleted."))
        return super().unlink()

    # ---------------------------------------------------------
    # VALIDATION
    # ---------------------------------------------------------
    def _validate_deposit(self):
        self.ensure_one()
        if not self.receipt_ids:
            raise UserError(_("Please add at least one Receipt."))
        if not self.bank_journal_id:
            raise UserError(_("Please select the Bank."))
        if not self.bank_journal_id.default_account_id:
            raise UserError(_("Please configure a default account on journal '%s'.")
                            % self.bank_journal_id.display_name)

        for rec in self.receipt_ids:
            if rec.state != "approved":
                raise UserError(_("Receipt %s is not approved.") % rec.name)
            if rec.deposit_id and rec.deposit_id != self:
                raise UserError(_("Receipt %s is already in deposit %s.")
                                % (rec.name, rec.deposit_id.name))

            if self.deposit_type == "cash":
                if not rec.move_id:
                    raise UserError(_("Receipt %s has no journal entry.") % rec.name)
                if not rec.journal_id.default_account_id:
                    raise UserError(_("Please configure a default account on journal '%s'.")
                                    % rec.journal_id.display_name)
            else:
                # CHANGED: cheques must be 'received' (pending) when sent to the bank
                if rec.cheque_status != "pending" and rec.deposit_id != self:
                    raise UserError(_("Only received (pending) cheques can be deposited (%s).")
                                    % rec.name)
                if not rec.line_ids or rec.line_ids.filtered(lambda l: not l.revenue_account_id):
                    raise UserError(_("Receipt %s has no revenue account on its lines.") % rec.name)
                #if not rec.revenue_account_id:
                #    raise UserError(_("Receipt %s has no revenue account.") % rec.name)

    # ---------------------------------------------------------
    # CHEQUE: SEND TO BANK
    # ---------------------------------------------------------
    def _send_cheques_to_bank(self):
        """NEW: cheque deposit approved = sent to bank.
        Each cheque -> Banked, linked to this deposit/bank. No journal entry here;
        revenue is posted per cheque on the receipt when it is cleared."""
        self.ensure_one()
        self._validate_deposit()
        self.receipt_ids.write({
            "deposit_id": self.id,
            "deposit_journal_id": self.bank_journal_id.id,
            "cheque_status": "deposited_not_cleared",
        })
        # Whole slip sent to bank -> Deposited
        super(RevenueBankDeposit, self).write({"amount_paid": self.amount_total})
        self.message_post(body=_("%s cheque(s) sent to bank %s.")
                          % (len(self.receipt_ids), self.bank_journal_id.display_name))

    # ---------------------------------------------------------
    # ACTIONS
    # ---------------------------------------------------------
    def action_open_payment_wizard(self):
        """'Deposit Amount' button - cash deposits only."""
        self.ensure_one()
        # CHANGED: cash only
        if self.deposit_type != "cash":
            raise UserError(_("Cheque deposits are posted per cheque when the cheque is cleared."))
        if self.state != "approved":
            raise UserError(_("Only approved deposits can be deposited."))
        if self.deposit_status == "deposited":
            raise UserError(_("This deposit is already fully deposited."))
        self._validate_deposit()
        return {
            "type": "ir.actions.act_window",
            "name": _("Deposit Amount"),
            "res_model": "revenue.bank.deposit.payment.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_deposit_id": self.id},
        }

    def action_cancel(self):
        """Cancel (= deface) a deposit form before money is posted to the bank.
        No reversal: the receipt's own entry is untouched and the receipts are
        freed so a new deposit form can be generated."""
        for dep in self:
            if dep.state == "cancelled":
                continue

            # Cash: block once a deposit amount has been posted to the bank
            if dep.move_ids:
                raise UserError(_(
                    "Deposit %s already has an amount posted to the bank and "
                    "cannot be cancelled."
                ) % dep.name)

            # Cheque: block once any cheque is cleared/bounced; else undo 'banked'
            if dep.deposit_type == "cheque":
                done = dep.receipt_ids.filtered(
                    lambda r: r.cheque_status in ("cleared", "bounced"))
                if done:
                    raise UserError(_("Cannot cancel %s: cheques already cleared/bounced:\n%s")
                                    % (dep.name, "\n".join(done.mapped("name"))))
                dep.receipt_ids.filtered(lambda r: r.cheque_status == "banked") \
                    .write({"cheque_status": "pending"})

            # Free the receipts for a new deposit form
            dep.receipt_ids.filtered(lambda r: r.deposit_id == dep).write({
                "deposit_id": False,
                "deposit_journal_id": False,
            })

            dep.sudo().write({
                "state": "cancelled",
                "amount_paid": 0.0,
            })
        return True

    # ---------------------------------------------------------
    # ACCOUNTING (cash only)
    #   One entry per deposit payment:
    #   Dr Bank (total)
    #   Cr Cash journal account
    # ---------------------------------------------------------
    def _allocate_amount(self, amount):
        """Split `amount` across receipts in date order (FIFO),
        skipping what is already deposited. Returns [(receipt, amount)]."""
        self.ensure_one()
        cur = self.currency_id
        to_skip = self.amount_paid
        remaining = amount
        allocation = []

        for rec in self.receipt_ids.sorted(lambda r: (r.date, r.id)):
            open_amt = rec.amount
            if cur.compare_amounts(to_skip, 0) > 0:
                used = min(open_amt, to_skip)
                open_amt = cur.round(open_amt - used)
                to_skip = cur.round(to_skip - used)
            if cur.compare_amounts(open_amt, 0) <= 0:
                continue
            if cur.compare_amounts(remaining, 0) <= 0:
                break
            take = min(open_amt, remaining)
            allocation.append((rec, cur.round(take)))
            remaining = cur.round(remaining - take)
        return allocation

    def _prepare_move_vals(self, amount, date, ref):
        self.ensure_one()
        bank_journal = self.bank_journal_id
        currency = self.currency_id
        exchange_rate = currency._get_conversion_rate(
            currency, self.company_id.currency_id, self.company_id, date)

        # CHANGED: cash only -> credit the cash journal account
        def _credit_account(rec):
            return rec.journal_id.default_account_id

        # Dr Bank - combined amount
        lines = [Command.create({
            "name": _("Bank Deposit %s") % self.name,
            "account_id": bank_journal.default_account_id.id,
            "currency_id": currency.id,
            "amount_currency": amount,
            "debit": amount,
            "credit": 0.0,
        })]

        # Cr Cash - one line per cash account; label lists all receipts using it
        groups = {}
        for rec, rec_amount in self._allocate_amount(amount):
            account = _credit_account(rec)
            groups[account] = groups.get(account, 0.0) + rec_amount

        for credit_account, group_amount in groups.items():
            receipts = self.receipt_ids.filtered(
                lambda r: _credit_account(r) == credit_account)
            partners = receipts.mapped("partner_id")
            line_amount = currency.round(group_amount)
            lines.append(Command.create({
                "name": ", ".join(receipts.mapped("name")),
                "account_id": credit_account.id,
                "partner_id": partners.id if len(partners) == 1 else False,
                "currency_id": currency.id,
                "amount_currency": -line_amount,
                "debit": 0.0,
                "credit": line_amount,
            }))

        partners = self.receipt_ids.mapped("partner_id")
        vals = {
            "move_type": "entry",
            "date": date,
            "journal_id": bank_journal.id,
            "treasury_type": bank_journal.treasury_type,
            "ref": ref,
            "partner_id": partners.id if len(partners) == 1 else False,
            "exchange_rate": exchange_rate,
            "currency_id": currency.id,
            "amount": amount,
            "line_ids": lines,
        }

        # Segments: copy only when all receipts share the same value
        for i in range(1, 11):
            segs = self.receipt_ids.mapped(f"segment{i}")
            if len(segs) == 1:
                vals[f"segment{i}"] = segs.id
        return vals

    # ---------------------------------------------------------
    # SMART BUTTONS
    # ---------------------------------------------------------
    def action_view_journal_entry(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Journal Entries"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.move_ids.ids)],
        }

    def action_view_receipts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Receipts"),
            "res_model": "revenue.receipt",
            "view_mode": "list,form",
            "domain": [("id", "in", self.receipt_ids.ids)],
        }