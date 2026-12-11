from odoo import models, fields, api,_
from odoo.exceptions import ValidationError



class SubStatus(models.Model):
    _inherit = "sub.status"
    
    
    
    
    status_type = fields.Selection(
    selection_add=[            
            ('cancel','Cancel')        
        ],ondelete={         
        'cancel': 'set default',  
    },default='')
    
    before_budget_approval=fields.Boolean(string="Before Budget Approval")
    after_budget_approval=fields.Boolean(string="After Budget Approval")   
    show_budget_fields = fields.Boolean(compute="_compute_show_budget_fields",store=False)
    has_comment=fields.Boolean(string="Has Comment")
    reason=fields.Text(string="Reason")
    message=fields.Text(string="Message")

    @api.depends('status_type', 'model_ids')
    def _compute_show_budget_fields(self):
        for rec in self:
            rec.show_budget_fields = (rec.status_type == 'edit' and
                any(m.model == 'procurement.plan' for m in rec.model_ids)
            )
            
    
    
    
    
    # @api.constrains('status_type', 'model_ids')
    # def _check_procurement_plan_status_type(self):
    #     for rec in self:
    #         if rec.status_type in ('cancel'):
    #             model_names = rec.model_ids.mapped('model')
    #
    #             if model_names != ['procurement.plan']:
    #                 raise ValidationError(
    #                     "Cancel status type "
    #                     "can only be used when Model is 'procurement.plan' only."
    #                 )
    
    
            
    
    
    