from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import json


class AccountAccount(models.Model):
    _inherit = "account.account"

    show_in_re = fields.Boolean(string="Show in RE")
    show_in_net_re = fields.Boolean(string="Show in Net RE")

    budget_category = fields.Selection(
    [('recurrent', 'Recurrent'), ('capital', 'Capital'), ('recurrent_capital', 'Recurrent and Capital'),],
    string="Budget Category", default="recurrent_capital",
)

    # @api.constrains('show_in_re', 'show_in_net_re')
    # def _check_show_in_re_and_net_re(self):
    #     for rec in self:
    #         if rec.show_in_re and rec.show_in_net_re:
    #             raise ValidationError(
    #                 "Both 'Show in RE' and 'Show in Net RE' cannot be enabled at the same time."
    #             )

    @api.onchange('show_in_re')
    def _onchange_show_in_re(self):
        if self.show_in_net_re:
            self.show_in_net_re = False
            
            
    
    
    
            
            
    
   
            
            
    
    
    
            
            
            
            
            
