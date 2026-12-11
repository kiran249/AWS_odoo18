from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_is_zero


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    remaining_qty_to_reverse = fields.Float(
        string="Remaining Qty to Reverse",
        copy=False,
        help="Quantity still available for reversal from the original vendor "
        "bill line at the time this reversal line was generated. Used to "
        "validate that the reversal quantity does not exceed what is left "
        "to reverse.",
    )

    @api.onchange("quantity")
    def _onchange_quantity_check_reversal(self):
        for line in self:
            if line.remaining_qty_to_reverse == 0.0:
                continue

            if line.quantity <= 0:
                raise ValidationError(
                    _("Quantity must be greater than zero.")
                )

            if line.quantity > line.remaining_qty_to_reverse:
                raise ValidationError(
                    _(
                        "Reversal quantity (%(qty)s) cannot exceed the "
                        "remaining quantity available to reverse (%(remaining)s).",
                        qty=line.quantity,
                        remaining=line.remaining_qty_to_reverse,
                    )
                )

    # @api.constrains("quantity", "remaining_qty_to_reverse")
    # def _check_reversal_quantity(self):
    #     for line in self:
    #         if not line.move_id.is_payment_reversal or not line.remaining_qty_to_reverse:
    #             continue

    #         if line.quantity <= 0:
    #             raise ValidationError(
    #                 _("Reversal quantity must be greater than zero.")
    #             )

    #         if line.quantity > line.remaining_qty_to_reverse:
    #             raise ValidationError(
    #                 _(
    #                     "Reversal quantity (%(qty)s) cannot exceed the "
    #                     "remaining quantity available to reverse (%(remaining)s).",
    #                     qty=line.quantity,
    #                     remaining=line.remaining_qty_to_reverse,
    #                 )
    #             )
