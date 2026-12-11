from odoo import api, fields, models,_
from odoo.exceptions import UserError

class AccountPayment(models.Model):
    _inherit = "account.payment"
    
    
    def unlink(self):
        for line in self:
            if line.name != '/':
               raise UserError(_("To keep the audit trail, you can not delete Payment once they have been assigned with a Number. Instead, you can cancel the Payment."))
            else:
                return super(AccountPayment, line).unlink()