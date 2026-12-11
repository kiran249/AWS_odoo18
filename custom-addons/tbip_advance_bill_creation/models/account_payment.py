from odoo import api, fields, models, _



class AccountPayment(models.Model):
    _inherit = "account.payment"
    
    purchase_id = fields.Many2one(
            'purchase.order',
            string="Purchase Order",
            
        )
    
    @api.onchange('purchase_id')
    def _onchange_purchase_id(self):
        for rec in self:
            if rec.purchase_id:
                rec.amount = rec.purchase_id.amount_total