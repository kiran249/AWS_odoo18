from odoo import models, fields, api, _


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'
  
      
    def _create_payment_vals_from_wizard(self, batch_result):
        res = super()._create_payment_vals_from_wizard(batch_result)   
        # Copy segments from the invoice/bill
        if batch_result.get('lines'):
            invoice = batch_result['lines'][0].move_id
            for i in range(1, 11):
                seg_field = f'segment{i}'
                if hasattr(invoice, seg_field) and getattr(invoice, seg_field):
                    res[seg_field] = getattr(invoice, seg_field).id
    
        return res