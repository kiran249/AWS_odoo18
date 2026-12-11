from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree




class PurchaseRequisition(models.Model):
    _name = "purchase.requisition"
    _inherit = ["purchase.requisition", "tier.validation"]
    _state_from = ["draft", "pending_approval","confirmed"]
    _state_to = ["confirmed"]
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','purchase_requisition_id',string="History")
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
    
    
    def _segments_match(self, tier):
        """Override to ignore segments for budgets."""
        return True
   
    def action_approve(self):
        for rec in self:
            if rec.state != 'confirmed':
                rec.sudo().write({'state': 'confirmed'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['done','confirmed','pending_approval']:
                raise UserError(_("Only entries in 'Posted', 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True
    
    def _tier_definition_segments_exact_equal(self, record, tier_definition):
        return True
    
    
    
    
    




        
        
