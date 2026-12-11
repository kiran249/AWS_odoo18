from odoo import api, fields, models,_,Command


class AccountPayment(models.Model):
    _inherit = "account.payment"

    treasury_transferred = fields.Boolean(
        string="Treasury Transferred",
        default=False,
        copy=False,
        readonly=True,
    )

    treasury_transfer_move_id = fields.Many2one(
        "account.move",
        string="Treasury Transfer",
        copy=False,
        readonly=True,
    )

    treasury_transfer_count = fields.Integer(
        string="Treasury Transfer",
        compute="_compute_treasury_transfer_count",
    )


    def _transfer_to_treasury(self):
        
        AccountMove = self.env["account.move"]
        Journal = self.env["account.journal"]

        for payment in self:

            # ---------------------------------------------------------
            # Only paid payments
            # ---------------------------------------------------------
            if payment.state != "paid":
                continue

            # ---------------------------------------------------------
            # Already transferred
            # ---------------------------------------------------------
            if payment.treasury_transferred:
                continue

            # ---------------------------------------------------------
            # Only customer invoice payments
            # Vendor bill payments are ignored
            # ---------------------------------------------------------
            customer_invoices = payment.reconciled_invoice_ids.filtered(
                lambda invoice: invoice.move_type == "out_invoice"
            )

            if not customer_invoices:
                continue

            # ---------------------------------------------------------
            # Invoice
            # ---------------------------------------------------------
            invoice = customer_invoices[0]

            # ---------------------------------------------------------
            # Find Source of Fund segment dynamically
            # ---------------------------------------------------------
            source_of_fund_account = False

            for i in range(1, 11):
                segment = getattr(
                    invoice,
                    f"segment{i}",
                    False
                )

                if (
                    segment
                    and segment.plan_id
                    and segment.plan_id.source_of_fund
                ):
                    source_of_fund_account = segment
                    break

            # ---------------------------------------------------------
            # No Source of Fund segment found
            # ---------------------------------------------------------
            if not source_of_fund_account:
                continue

            # ---------------------------------------------------------
            # Source of Fund must be zero balance
            # ---------------------------------------------------------
            if not source_of_fund_account.is_zero_balance:
                continue

            # ---------------------------------------------------------
            # Find Central Treasury Journal
            # ---------------------------------------------------------
            treasury_journal = Journal.search(
                [
                    ("is_treasury", "=", True),
                    ("company_id", "=", payment.company_id.id),
                ],
                limit=1,
            )

            if not treasury_journal:
                raise UserError(
                    _("No Central Journal is configured for company %s.")
                    % payment.company_id.display_name
                )

            # ---------------------------------------------------------
            # Central Journal Default Account
            # ---------------------------------------------------------
            treasury_account = treasury_journal.default_account_id

            if not treasury_account:
                raise UserError(
                    _(
                        "No default account is configured on Central "
                        "Journal %s."
                    )
                    % treasury_journal.display_name
                )

            # ---------------------------------------------------------
            # Payment Journal Default Account
            # ---------------------------------------------------------
            payment_journal = payment.journal_id
            payment_account = payment_journal.default_account_id

            if not payment_account:
                raise UserError(
                    _(
                        "No default account is configured on payment "
                        "journal %s."
                    )
                    % payment_journal.display_name
                )

            # ---------------------------------------------------------
            # Transfer Amount
            # ---------------------------------------------------------
            amount = payment.amount

            if amount <= 0:
                raise UserError(
                    _("Transfer amount must be greater than zero for %s.")
                    % payment.display_name
                )

            # ---------------------------------------------------------
            # Prepare Transfer Move
            # ---------------------------------------------------------
            transfer_vals = {
                "move_type": "entry",
                "journal_id": treasury_journal.id,
                "date": fields.Date.context_today(payment),
                "partner_id": payment.partner_id.id,
                "ref": _("Treasury Transfer - %s") % payment.display_name,
            }

            # ---------------------------------------------------------
            # Copy ALL segments from invoice
            # ---------------------------------------------------------
            for i in range(1, 11):
                segment = getattr(
                    invoice,
                    f"segment{i}",
                    False
                )

                if segment:
                    transfer_vals[f"segment{i}"] = segment.id

            # ---------------------------------------------------------
            # Transfer Journal Entry Lines
            # ---------------------------------------------------------
            transfer_vals["line_ids"] = [
                Command.create({
                    "account_id": treasury_account.id,
                    "debit": amount,
                    "credit": 0.0,
                    "name": _("Transfer to Central Treasury"),
                }),
                Command.create({
                    "account_id": payment_account.id,
                    "debit": 0.0,
                    "credit": amount,
                    "name": _("Transfer from %s") % payment_journal.name,
                }),
            ]

            # ---------------------------------------------------------
            # Create Transfer Journal Entry
            # ---------------------------------------------------------
            transfer_move = AccountMove.create(transfer_vals)

            # ---------------------------------------------------------
            # Post Transfer
            # ---------------------------------------------------------
            transfer_move.action_post()

            # ---------------------------------------------------------
            # Mark Payment as Transferred
            # ---------------------------------------------------------
            payment.write({
                "treasury_transferred": True,
                "treasury_transfer_move_id": transfer_move.id,
            })

        return True

    @api.model
    def _cron_transfer_paid_invoice_payments_to_treasury(self):
        """
        Find paid payments originating from customer invoices and
        transfer them to the central treasury journal.

        Vendor bill payments and payments not related to customer
        invoices are ignored.
        """

        payments = self.search([
            ("state", "=", "paid"),
            ("treasury_transferred", "=", False),
        ])

        for payment in payments:

            # Only customer invoice payments
            customer_invoices = payment.reconciled_invoice_ids.filtered(
                lambda invoice: invoice.move_type == "out_invoice"
            )

            if not customer_invoices:
                continue

            payment._transfer_to_treasury()


    @api.depends("treasury_transfer_move_id")
    def _compute_treasury_transfer_count(self):
        for payment in self:
            payment.treasury_transfer_count = (
                1 if payment.treasury_transfer_move_id else 0
            )

    def action_view_treasury_transfer(self):
        self.ensure_one()

        if not self.treasury_transfer_move_id:
            return False

        return {
            "type": "ir.actions.act_window",
            "name": "Treasury Transfer",
            "res_model": "account.move",
            "view_mode": "form",
            "res_id": self.treasury_transfer_move_id.id,
            "target": "current",
        }