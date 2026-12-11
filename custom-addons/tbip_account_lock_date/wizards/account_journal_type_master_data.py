from odoo import fields, models


class AccountJournalTypeMasterDate(models.Model):
    _name = "account.journal.type.master.data"
    _description = "Journal Type Master Date"

    # =============================================================
    # COMPANY RELATION
    # =============================================================

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        ondelete="cascade",
    )

    # =============================================================
    # ANALYTIC ACCOUNT / ORGANIZATION RELATION
    # =============================================================

    analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="Organization",
        ondelete="cascade",
    )

    # =============================================================
    # ORGANIZATION IDENTIFIER USED BY WIZARD
    # =============================================================

    segment1_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="Segment 1",
    )

    # =============================================================
    # LOCK DATES
    # =============================================================

    sale_lock_date = fields.Date(
        string="Revenue",
        help="Prevents creation and modification of entries in sales journals "
             "prior to the defined date inclusive.",
    )

    purchase_lock_date = fields.Date(
        string="Procurement",
        help="Prevents creation and modification of entries in purchase journals "
             "prior to the defined date inclusive.",
    )

    bank_lock_date = fields.Date(
        string="Bank",
        help="Prevents creation and modification of entries in bank journals "
             "prior to the defined date inclusive.",
    )

    cash_lock_date = fields.Date(
        string="Cash",
        help="Prevents creation and modification of entries in cash journals "
             "prior to the defined date inclusive.",
    )

    credit_lock_date = fields.Date(
        string="Credit",
        help="Prevents creation and modification of entries in credit journals "
             "prior to the defined date inclusive.",
    )

    general_lock_date = fields.Date(
        string="Miscellaneous",
        help="Prevents creation and modification of entries in general journals "
             "prior to the defined date inclusive.",
    )

    # =============================================================
    # WIZARD RELATION
    # =============================================================

    lock_wizard_id = fields.Many2one(
        comodel_name="account.update.lock_to_date",
        string="Lock Date Wizard",
        ondelete="cascade",
    )