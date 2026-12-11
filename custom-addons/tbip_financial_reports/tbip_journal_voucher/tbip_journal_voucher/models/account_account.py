from odoo import api, fields, models, _



class AccountAccount(models.Model):
    _inherit = "account.account"
    
    
    use_in_payments = fields.Boolean(string='Use in Payments')
    use_in_contra = fields.Boolean(string='Use in Contra')