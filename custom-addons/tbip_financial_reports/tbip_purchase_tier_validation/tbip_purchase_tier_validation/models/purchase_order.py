# Copyright 2017 ForgeFlow S.L.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models,fields,api,_
import json


class PurchaseOrder(models.Model):
    _name = "purchase.order"
    _inherit = ["purchase.order", "tier.validation"]
    _state_from = ["draft","sent","to approve","pending_approval","approved"]
    _state_to = ["purchase"]

    _tier_validation_manual_config = False
    
    
    move_history_ids=fields.One2many('history.move','purchase_id',string="History")
    partner_domain = fields.Char(compute="_compute_partner_domain_html")
    
    
    
    # state = fields.Selection([
    #     ('draft', 'RFQ'),
    #     ('pending_approval', 'Pending Approval'),
    #     ('approved', 'Approved'),
    #     ('sent', 'RFQ Sent'),
    #     ('to approve', 'To Approve'),
    #     ('purchase', 'Purchase Order'),
    #     ('done', 'Locked'),
    #     ('cancel', 'Cancelled')
    # ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)
    
    state = fields.Selection(
    selection_add=[
        ('draft', 'RFQ'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('sent', 'RFQ Sent'),
        ('to approve', 'To Approve'),
        ('purchase', 'Purchase Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled')
        ])
    

    
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    show_confirm_button = fields.Boolean(compute='_compute_show_confirm_button',store=False)


    @api.depends('state', 'need_validation')
    def _compute_show_confirm_button(self):
        for order in self:
            if order.need_validation:
                order.show_confirm_button = order.state == 'approved'
            else:
                order.show_confirm_button = order.state in ('draft', 'approved')
    
    
    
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
    
    
    
    @api.depends('company_id')
    def _compute_partner_domain_html(self):
        today = fields.Date.today()   
        for rec in self:
            domain = (
                "[('supplier_rank','>',0),"
                "('state','=','approved'),"
                "('sub_status_id.status_type','=','active'),"
                "('valid_from','<=','%s'),"
                "('valid_to','>=','%s'),"
                "'|',('parent_id','=',False),('is_company','=',True)"
                "]"
            ) % (today, today)
    
            rec.partner_domain = domain
    
    
    
    
    
