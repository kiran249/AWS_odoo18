from odoo import models,fields
from odoo.exceptions import UserError,ValidationError
from lxml import etree

class HrEmployee(models.Model):
    _name = "hr.employee"
    _inherit = ["hr.employee", "tier.validation"]
    _state_from = ["new", "pending_approval", "active"]

    move_history_ids = fields.One2many('history.move', 'employee_id', string="History")
    state = fields.Selection([
        ('new', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('active', 'Approved'),
    ], 'Status', default='new', index=True,copy=False, tracking=True)

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")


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

    # def _segments_match(self, tier):
    #     """Override to ignore segments for employees."""
    #     return True

    def action_approve(self):
        for rec in self:
            if rec.state != 'active':
                # active_status = self._get_employee_sub_status("active")
                rec.sudo().write({'state': 'active'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state != 'new':
                # raise UserError(_("Only entries in 'Approved' or 'Pending Approval' state can be reset to draft."))
                rec.sudo().write({'state': 'new'})
        return True
    
    def _tier_definition_segments_exact_equal(self, record, tier_definition):
        return True

    




        
        