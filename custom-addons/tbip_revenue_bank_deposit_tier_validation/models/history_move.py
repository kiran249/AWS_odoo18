from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"

    revenue_bank_deposit_id = fields.Many2one(
        "revenue.bank.deposit", string="Revenue Bank Deposit", ondelete="cascade"
    )
