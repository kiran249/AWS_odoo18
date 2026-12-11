from odoo import api, fields, models, _

class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    self_processing = fields.Boolean(
        string="Self Processing",
        help="If enabled, bills of this organisation are processed by "
             "the organisation's own users instead of the treasury.")
    
    treasury_type = fields.Selection([
        ('central_treasury', 'State Treasury'),
        ('provincial_treasury', 'Provincial Treasury'),
        ('district_treasury', 'District Treasury'),
        ('self_processing', 'Self Processing'),
    ], string="Treasury Type", copy=True)

    @api.onchange('treasury_type')
    def _onchange_treasury_type(self):
        self.self_processing = self.treasury_type == 'self_processing'

    @api.onchange('self_processing')
    def _onchange_self_processing(self):
        if self.self_processing:
            self.treasury_type = 'self_processing'
        elif self.treasury_type == 'self_processing':
            self.treasury_type = False