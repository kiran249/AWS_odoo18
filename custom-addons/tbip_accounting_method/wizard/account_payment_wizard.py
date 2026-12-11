from odoo import models,fields,api,_



class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'
    
    
    def action_create_payments(self):
        """
        Override to pass context flag to skip commitment entries
        when creating payments from the payment wizard.
        """
        return super(AccountPaymentRegister, self.with_context(from_payment_wizard=True)).action_create_payments()