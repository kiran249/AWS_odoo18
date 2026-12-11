from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class PublicDepositConvertWizard(models.TransientModel):
    _name = "public.deposit.convert.wizard"

    deposit_id = fields.Many2one(
        "public.deposit",
        required=True,
    )

    currency_id = fields.Many2one(
        related="deposit_id.currency_id"
    )

    available_amount = fields.Monetary(
        related="deposit_id.remaining_amount"
    )

    convert_amount = fields.Monetary(
        required=True
    )

    def action_confirm(self):
        self.ensure_one()

        if self.convert_amount <= 0:
            raise ValidationError(_("Amount must be greater than zero."))

        if self.convert_amount > self.available_amount:
            raise ValidationError(
                _("Cannot convert more than remaining amount.")
            )

        self.deposit_id._convert_to_revenue(
            self.convert_amount
        )