from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        moves = batch_result["lines"].move_id
        company = self.company_id
        account = company.smart_cash_receivable_account_id
        if (
            moves
            and company.enable_smart_cash
            and account
            and all(m.bill_type_id.bill_type == "smart_cash_request_bill" for m in moves)
        ):
            vals["destination_account_id"] = account.id
            if len(moves) == 1:
                vals["smart_cash_bill_id"] = moves.id
        return vals