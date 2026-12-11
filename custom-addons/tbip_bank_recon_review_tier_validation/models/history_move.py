
from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    bank_reconciliation_review_id = fields.Many2one(
        "bank.reconciliation.review",
        string="Bank Reconciliation Review",
        ondelete="cascade",
    )
