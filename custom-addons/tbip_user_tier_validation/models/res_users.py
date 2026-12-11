from odoo import models,fields,api,_,SUPERUSER_ID
from odoo.exceptions import UserError,ValidationError,AccessDenied
from lxml import etree





class ResUsers(models.Model):
    _name = "res.users"
    _inherit = ["res.users", "tier.validation"]
    _state_from = ["new", "pending_approval","active"]
   
   
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','user_id',string="History")
    # state = fields.Selection(compute=False, search='_search_state', string='Status',
    #             selection=[('new', 'Draft'),
    #                         ('pending_approval','Pending Approval'),
    #                         ('active', 'Approved')],default="new")
    
    state = fields.Selection(
    selection_add=[
        ('new', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('active', 'Approved')
        ],compute=False,default="new",search='_search_state')
    
    
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    
    # sub_status_id = fields.Many2one('sub.status', string="Sub Status")
    
    
    
    
    def _compute_tier_labels(self):
        user = self.env.user
    
        for record in self:
            reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
            
              
            tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id
            
    
            if tier_def:
                record.validate_label = tier_def.validate_button_label or "Validate"
                record.reject_label = tier_def.reject_button_label or "Reject"
                record.forward_label = tier_def.forward_button_label or "Forward"
                record.return_label = tier_def.return_button_label or "Return"
            else:
                record.validate_label = "Validate"
                record.reject_label = "Reject"
                record.forward_label = "Forward"
                record.return_label = "Return"
    
    def _get_validation_exceptions(self, extra_domain=None, add_base_exceptions=True):
        res = super()._get_validation_exceptions(extra_domain, add_base_exceptions)
        # we need to exclude amount_total,
        # otherwise editing manually the values on lines dirties the field at onchange
        # since it's not in readonly because readonly="not(review_ids)", it's then
        # sent at save, and will override the values set by the user
        # The other exclusions are needed to be able to generate the pdf
        # and send the invoice by email
        am_exceptions = [
            "lang",
            "tz",
            "tour_enabled",
            "notification_type"
           
        ]
        return res + am_exceptions
    
   
    def _segments_match(self, tier):
        """Override to ignore segments for users."""
        return True
    
   
    # def action_approve(self):
    #     for rec in self:
    #         user_model = self.env['ir.model'].search([('model', '=', 'res.users')], limit=1)
    #         sub_status = self.env['sub.status'].search([
    #             '|',('status_type', '=', 'new'),('status_type', '=', 'edit'),
    #             ('model_ids', 'in', user_model.id)
    #         ])
    #         active_sub_status = self.env['sub.status'].search([
    #             ('status_type', '=', 'active'),
    #             ('model_ids', 'in', user_model.id)
    #         ])
    #         if rec.state != 'active':
    #             rec.sudo().write({'state': 'active'})
    #             if rec.sub_status_id in sub_status:
    #                 rec.sudo().write({'sub_status_id': active_sub_status})
    #                 if rec.partner_id:
    #                     rec.partner_id.sudo().write({
    #                         'state': 'approved',
    #                         'sub_status_id': active_sub_status.id,
    #
    #                     })
    #
    #
    #             else:
    #                 rec.sudo().write({'active': False})
    #                 if rec.partner_id:
    #                     rec.partner_id.sudo().write({'active': False,
    #                                                  'state': 'draft',
    #                                                  'sub_status_id': rec.sub_status_id.id})
    #     return True
    
    def action_approve(self):
        for rec in self:
            user_model = self.env['ir.model'].search([
                ('model', '=', 'res.users')
            ], limit=1)
    
            allowed_sub_status = self.env['sub.status'].search([
                '|', '|',
                ('status_type', '=', 'new'),
                ('status_type', '=', 'edit'),
                ('status_type', '=', 'active'),
                ('model_ids', 'in', user_model.id)
            ])
    
            active_sub_status = self.env['sub.status'].search([
                ('status_type', '=', 'active'),
                ('model_ids', 'in', user_model.id)
            ], limit=1)
    
            
            if rec.state != 'active':
                rec.sudo().write({'state': 'active'})
    
            
            if rec.sub_status_id.status_type in ('new', 'edit','active'):
                rec.sudo().write({'sub_status_id': active_sub_status.id})
                if rec.partner_id:
                    rec.partner_id.sudo().write({
                        'state': 'approved',
                        'sub_status_id': active_sub_status.id,
                    })
    
            
            elif rec.sub_status_id.status_type == 'active':
                pass
    
            
            else:
                rec.sudo().write({'active': False})
                if rec.partner_id:
                    rec.partner_id.sudo().write({
                        'active': False,
                        'state': 'draft',
                        'sub_status_id': rec.sub_status_id.id,
                    })
    
        return True

    
    
    


    def action_reset_to_draft(self):
        for rec in self:
            if rec.state != 'new':
                rec.sudo().write({'state': 'new'})
                if rec.id not in (1, 2):
                    rec.with_user(SUPERUSER_ID).write({
                        'password': rec.password,
                        'new_password': rec.password
                    })
        return True
    
    
    # @api.model
    # def create(self, vals):
    #     user_model = self.env['ir.model'].search([('model', '=', 'res.users')], limit=1)
    #     sub_status = self.env['sub.status'].search([
    #         ('status_type', '=', 'new'),
    #         ('model_ids', 'in', user_model.id)
    #     ], limit=1)
    #     if sub_status:
    #         vals['sub_status_id'] = sub_status.id
    #     return super(ResUsers, self).create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        user_model = self.env['ir.model'].search(
            [('model', '=', 'res.users')],
            limit=1
        )

        sub_status = self.env['sub.status'].search(
            [
                ('status_type', '=', 'new'),
                ('model_ids', 'in', user_model.id)
            ],
            limit=1
        )

        if sub_status:
            for vals in vals_list:
                vals['sub_status_id'] = sub_status.id

        return super().create(vals_list)
    
    def toggle_active(self):
        if not self.env.user.has_group('tbip_user_tier_validation.group_allow_user_archive'):
            raise UserError(
                _("You are not allowed to archive users.\n"
                  "Only users in the 'Allow Users Archive/Unarchive' group can perform this action.")
            )
        return super().toggle_active()
    
    def _check_credentials(self, credential, env):
        if self.id not in (1, 2) and self.state != 'active':
            raise AccessDenied(_("Access Denied and Pending Approval"))
        elif self.id not in (1, 2) and self.state == 'active' and self.sub_status_id.status_type == 'inactive':
            raise AccessDenied(_("Access Denied to Inactive User"))
        return super(ResUsers, self)._check_credentials(credential, env)
    
    
    def _tier_definition_segments_exact_equal(self, record, tier_definition):
        return True
    
    
    
   
    
    
    




        
        