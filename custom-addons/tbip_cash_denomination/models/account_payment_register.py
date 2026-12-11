from odoo import Command, models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _post_payments(self, to_process, edit_mode=False):
        cash = [v for v in to_process
                if v['payment'].journal_id.type == 'cash']
        other = [v for v in to_process
                 if v['payment'].journal_id.type != 'cash']
        for vals in cash:
            payment = vals['payment']
            payment.cash_reconcile_line_ids = [
                Command.set(vals['to_reconcile'].ids)]
            # show the draft payment on the invoice (Payments smart button)
            vals['to_reconcile'].move_id.matched_payment_ids = [
                Command.link(payment.id)]
        return super()._post_payments(other, edit_mode=edit_mode)

    def _reconcile_payments(self, to_process, edit_mode=False):
        # cash payments are reconciled later, when they are posted
        other = [v for v in to_process
                 if v['payment'].journal_id.type != 'cash']
        return super()._reconcile_payments(other, edit_mode=edit_mode)