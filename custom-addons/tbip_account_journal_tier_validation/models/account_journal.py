# Copyright 2017 ForgeFlow S.L.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models,fields,api,_
import json


class AccountJournal(models.Model):
    _name = "account.journal"
    _inherit = ["account.journal", "tier.validation"]
    _state_from = ["draft","pending_approval"]
    _state_to = ["approved"]

    _tier_validation_manual_config = False
    
    
    move_history_ids=fields.One2many('history.move','account_journal_id',string="History")  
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
    
    
    
    
    def action_approve(self):
        for rec in self:
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True
    
    def button_draft(self):
        for rec in self:
            if rec.state != 'draft':
                rec.sudo().write({'state': 'draft'})
        return True
        
    
    
    
    
    
    
    
    
