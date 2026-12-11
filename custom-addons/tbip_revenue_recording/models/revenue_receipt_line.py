from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class RevenueReceiptLine(models.Model):
    _name = "revenue.receipt.line"
    _description = "Revenue Receipt Line"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    receipt_id = fields.Many2one("revenue.receipt", required=True, ondelete="cascade", index=True)
    currency_id = fields.Many2one(related="receipt_id.currency_id", store=True)
    revenue_account_id = fields.Many2one("account.account", string="Revenue Account", required=True)
    description = fields.Char(string="Description")
    amount = fields.Monetary(string="Amount", required=True)

    segment1 = fields.Many2one(related="receipt_id.segment1", store=True, readonly=True)
    segment2 = fields.Many2one(related="receipt_id.segment2", store=True, readonly=True)
    segment3 = fields.Many2one(related="receipt_id.segment3", store=True, readonly=True)
    segment4 = fields.Many2one(related="receipt_id.segment4", store=True, readonly=True)
    segment5 = fields.Many2one(related="receipt_id.segment5", store=True, readonly=True)
    segment6 = fields.Many2one(related="receipt_id.segment6", store=True, readonly=True)
    segment7 = fields.Many2one(related="receipt_id.segment7", store=True, readonly=True)
    segment8 = fields.Many2one(related="receipt_id.segment8", store=True, readonly=True)
    segment9 = fields.Many2one(related="receipt_id.segment9", store=True, readonly=True)
    segment10 = fields.Many2one(related="receipt_id.segment10", store=True, readonly=True)

    @api.constrains("amount")
    def _check_amount_positive(self):
        for line in self:
            if line.amount <= 0:
                raise ValidationError(_("Line amount must be greater than zero."))