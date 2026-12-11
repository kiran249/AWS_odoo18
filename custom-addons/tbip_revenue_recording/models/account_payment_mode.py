from odoo import fields, models


class AccountPaymentMode(models.Model):
    _inherit = "account.payment.mode"

    payment_category = fields.Selection(
        [
            ("cash", "Cash"),
            ("cheque", "Cheque"),
            ("eft", "EFT"),
            ("card", "Card"),
            ("rtgs","RTGS"),
            ('neft', 'NEFT'),
            ("other", "Other"),
        ],
        string="Payment Category",
    )