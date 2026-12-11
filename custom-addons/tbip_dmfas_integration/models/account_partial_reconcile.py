from odoo import api, models


class AccountPartialReconcile(models.Model):
    _inherit = "account.partial.reconcile"

    @api.model_create_multi
    def create(self, vals_list):

        reconciliations = super().create(vals_list)

        processed_payment_ids = set()

        for reconciliation in reconciliations:

            try:

                debit_line = reconciliation.debit_move_id
                credit_line = reconciliation.credit_move_id

                moves = (
                    debit_line.move_id
                    | credit_line.move_id)     

                vendor_bills = moves.filtered(lambda move:move.move_type == "in_invoice")

                debt_bills = vendor_bills.filtered(lambda bill:bill.is_debt)

                # Do not send confirmation when there
                # is no debt vendor bill.
                if not debt_bills:
                    continue

                payments = (
                    debit_line.payment_id
                    | credit_line.payment_id)

                if not payments:
                    continue

                for payment in payments:

                    # Avoid sending the same confirmation
                    # more than once in this create call.
                    if payment.id in processed_payment_ids:
                        continue

                    processed_payment_ids.add(payment.id)

                    payment.send_payment_confirmation(debt_bills=debt_bills)

            except Exception as error:         
                print(str(error))

        return reconciliations