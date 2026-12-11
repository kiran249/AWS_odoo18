from odoo import api,fields, models,_
from odoo.exceptions import ValidationError


class SubStatus(models.Model):
    _name = "sub.status"
    _description = "Sub Status"
    _rec_name="name"
    
    
    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(string="Name", required=True,translate=True,)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),],string="Status")
    model_ids=fields.Many2many('ir.model',string="Model")
    
    
    is_active=fields.Boolean(string="Active")
    is_edit=fields.Boolean(string="Edit")
    is_new = fields.Boolean(string="New")
    is_inactive= fields.Boolean(string="Inactive")
    is_suspended= fields.Boolean(string="Suspended")
    is_blacklisted= fields.Boolean(string="Blacklisted")
    
    
    
    status_type = fields.Selection([
    ('new', 'New'),
    ('edit', 'Edit'),
    ('active', 'Active'),
    ('inactive', 'Inactive'),
    ('suspended', 'Suspended'),
    ('blacklisted', 'Blacklisted'),
    ], string="Sub Status Type", required=True)
    
    
    
    
    
    
    
    @api.constrains('status_type', 'model_ids')
    def _check_unique_status_type_per_model(self):
        for rec in self:
            if rec.status_type == 'edit':
                continue
            for model in rec.model_ids:
                if self.search_count([
                    ('id', '!=', rec.id),
                    ('status_type', '=', rec.status_type),
                    ('model_ids', 'in', [model.id]),
                ]):
                    raise ValidationError(
                        "Only one sub status of this type is allowed per model."
                    )
    
    
    


    
