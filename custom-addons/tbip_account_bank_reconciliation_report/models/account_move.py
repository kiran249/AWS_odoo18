

from odoo import fields, models, api


class AccountMove(models.Model):
    _inherit = "account.move"

    is_reconciliation_correction = fields.Boolean(
        string="Reconciliation Correction",
        help="Tick this on a manual journal entry so it is reported under the "
        "Correction sections (Correction for Deposits / Correction in "
        "Payments) of the bank reconciliation report.",
        copy=False,
    )
    is_bank_charge = fields.Boolean(string="Bank Charge Entry")

    reconciliation_reviewed = fields.Boolean(
        string="Reconciliation Reviewed",
        copy=False,
        help="Set when an approved zero-difference bank reconciliation review "
        "covering this entry is confirmed.",
    )
    reconciliation_reviewed_date = fields.Date(
        string="Reviewed As Of", copy=False,
    )
    reconciliation_review_id = fields.Many2one(
        "bank.reconciliation.review",
        string="Reconciliation Review", copy=False,
    )

    @api.depends("is_bank_charge")
    def _compute_suitable_journal_ids(self):
        super()._compute_suitable_journal_ids()
        for move in self:
            if move.is_bank_charge:
                company = move.company_id or self.env.company
                bank_journals = self.env["account.journal"].search([
                    *self.env["account.journal"]._check_company_domain(
                        company
                    ),
                    ("type", "=", "bank"),
                ])
                move.suitable_journal_ids = bank_journals



class AccountPayment(models.Model):
    _inherit = "account.payment"

    reconciliation_reviewed = fields.Boolean(
        string="Reconciliation Reviewed",
        copy=False,
        help="Set when an approved zero-difference bank reconciliation review "
        "covering this payment is confirmed.",
    )
    reconciliation_reviewed_date = fields.Date(
        string="Reviewed As Of", copy=False,
    )
    reconciliation_review_id = fields.Many2one(
        "bank.reconciliation.review",
        string="Reconciliation Review", copy=False,
    )


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    statement_line_date = fields.Date(
        string="Statement Line Date",
        related="move_id.statement_line_id.date",
        store=True,
    )

class AccountAccount(models.Model):
    _inherit = "account.account"

    allow_bank_charge = fields.Boolean(
        string="Allowed for Bank Charges or Expenses",
        help="If set, this account can be used on bank-charge or expense journal entries.",
    )