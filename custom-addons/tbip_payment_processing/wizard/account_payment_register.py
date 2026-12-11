from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    # Set only when the standard Pay button is used on a single Debit Note
    # (in_refund payment reversal): the supplier pays back before the Debit
    # Note is recovered from a next bill.
    is_payment_reversal = fields.Boolean(
        compute="_compute_is_payment_reversal",
    )
    reversal_source_payment_id = fields.Many2one(
        comodel_name="account.payment",
        compute="_compute_is_payment_reversal",
        help="Original payment of the reversed bill: the Debit Note's Payment "
        "Request, else the payment reconciled with the bill.",
    )

    debit_note_justification = fields.Text(string="Justification")
    # Open balance of the Debit Note when the wizard opens: the amount can be
    # lowered for a partial payment, never raised above this.
    debit_note_max_amount = fields.Monetary(
        currency_field="currency_id",
        compute="_compute_debit_note_max_amount",
    )

    @api.depends("line_ids")
    def _compute_is_payment_reversal(self):
        for wizard in self:
            move = wizard.line_ids.move_id
            is_reversal = (
                len(move) == 1
                and move.move_type == "in_refund"
                and move.is_payment_reversal
            )
            wizard.is_payment_reversal = is_reversal
            wizard.reversal_source_payment_id = (
                move._reversal_source_payment() if is_reversal else False
            )
    
    @api.depends(
        "is_payment_reversal",
        "journal_id",
        "currency_id",
        "payment_date",
        "source_amount",
        "source_amount_currency",
    )
    def _compute_debit_note_max_amount(self):
        for wizard in self:
            wizard.debit_note_max_amount = 0.0
            if (
                wizard.is_payment_reversal
                and wizard.journal_id
                and wizard.currency_id
                and wizard.payment_date
            ):
                wizard.debit_note_max_amount = wizard._get_total_amounts_to_pay(
                    wizard.batches
                )["full_amount"]

    def _check_debit_note_amount(self):
        for wizard in self.filtered("is_payment_reversal"):
            if (
                wizard.currency_id.compare_amounts(
                    wizard.amount, wizard.debit_note_max_amount
                )
                > 0
            ):
                raise ValidationError(_(
                    "The amount cannot be more than the Debit Note balance (%s).",
                    wizard.currency_id.format(wizard.debit_note_max_amount),
                ))

    @api.onchange("amount")
    def _onchange_debit_note_amount(self):
        self._check_debit_note_amount()

    @api.depends("available_journal_ids")
    def _compute_journal_id(self):
        """Debit Note: receive in the journal of the original payment."""
        super()._compute_journal_id()
        for wizard in self.filtered("is_payment_reversal"):
            journal = wizard.reversal_source_payment_id.journal_id
            if journal and journal.id in wizard.available_journal_ids.ids:
                wizard.journal_id = journal

    @api.depends("payment_type", "journal_id")
    def _compute_payment_method_line_id(self):
        """Debit Note: Manual payment method."""
        super()._compute_payment_method_line_id()
        for wizard in self.filtered(lambda w: w.is_payment_reversal and w.journal_id):
            manual = wizard.journal_id._get_available_payment_method_lines(
                wizard.payment_type
            ).filtered(lambda line: line.code == "manual")[:1]
            if manual:
                wizard.payment_method_line_id = manual._origin

    def _get_communication(self, lines):
        """Debit Note: memo is the Debit Note reference."""
        move = lines.move_id
        if (
            len(move) == 1
            and move.move_type == "in_refund"
            and move.is_payment_reversal
            and move.ref
        ):
            return move.ref
        return super()._get_communication(lines)

    def _create_payment_vals_from_wizard(self, batch_result):
        """Debit Note: justification is mandatory and saved on the payment.
        Payment Mode is required on account.payment, so it is taken from the
        original payment."""
        vals = super()._create_payment_vals_from_wizard(batch_result)
        if self.is_payment_reversal:
            self._check_debit_note_amount()
            if not (self.debit_note_justification or "").strip():
                raise UserError(_(
                    "Please enter a justification for paying this Debit Note "
                    "directly instead of recovering it from the vendor's next bill."
                ))
            vals["debit_note_justification"] = self.debit_note_justification
            if self.reversal_source_payment_id.payment_mode:
                vals["payment_mode"] = self.reversal_source_payment_id.payment_mode.id
        return vals
