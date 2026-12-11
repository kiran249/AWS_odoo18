from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree




class OtherCommitment(models.Model):
    _name = "cash.release.t1.adjustment"
    _inherit = ["cash.release.t1.adjustment", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved"]
    
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','cash_release_t1_adjustment_id',string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    is_treasury_verified = fields.Boolean(string="Is Treasury Verified")

    def action_verify(self):
        for rec in self:
            if rec.state == 'approved':
                tier_reviews = rec.review_ids
                user_reviews = tier_reviews.filtered(
                    lambda r: r.status == "pending" and (self.env.user in r.reviewer_ids)
                )
                user_reviews.write(
                    {
                        "status": "approved",
                        "done_by": self.env.user.id,
                        "reviewed_date": fields.Datetime.now(),
                    }
                )
                rec.is_treasury_verified = True
    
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
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved','pending_approval']:
                raise UserError(_("Only Cash release t1 adjustment in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft', 'is_treasury_verified': False})
        return True
    
    
    




        
        