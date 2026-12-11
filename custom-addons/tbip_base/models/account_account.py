from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import json
from lxml import etree
from odoo.tools import cache
from odoo.tools.safe_eval import safe_eval


class AccountAccount(models.Model):
    _inherit = "account.account"
    
    system_defined = fields.Boolean(string="System Defined", help='This is system defined account')
    control_account=fields.Boolean(string="Control Account")
    
    chapter_group_id=fields.Many2one('account.chapter',string="Groups",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_chapter_id=fields.Many2one('account.chapter',string=" Sub Group")
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)

        
    @api.onchange('chapter_group_id')
    def _onchange_chapter_group(self):
        if not self.chapter_group_id:
            self.account_chapter_id = False
        else:
            if self.account_chapter_id and self.account_chapter_id.parent_id != self.chapter_group_id:
                self.account_chapter_id = False
                
    
    @api.depends('chapter_group_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.chapter_group_id:
                domain = [('parent_id', '=', rec.chapter_group_id.id)]
            else:
                domain = [('id', '=', False)]  # No sub-groups if group is empty
            rec.account_chapter_domain = json.dumps(domain)
            
            
    
    
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if record.account_chapter_id:
                record.account_chapter_id.write({
                    'account_ids': [(4, record.id)]
                })
        return records
    
    
    
    def write(self, vals):
        res = super().write(vals)
        for rec in self:
            if 'account_chapter_id' in vals:
                old_chapters = self.env['account.chapter'].search([('account_ids', 'in', rec.id)])
                for ch in old_chapters:
                    ch.write({'account_ids': [(3, rec.id)]})  
                if rec.account_chapter_id:
                    rec.account_chapter_id.write({'account_ids': [(4, rec.id)]}) 
        return res
    
    
    @api.constrains('chapter_group_id', 'account_chapter_id', 'account_type')
    def _check_budget_control_on_account(self):
        params = self.env['ir.config_parameter'].sudo()
        enable_budget_control = params.get_param('tbip_base.enable_budget_control')
        control_level = params.get_param('tbip_base.control_level')
        enable_budget_control = enable_budget_control in ['1', True, 'True']
    
        if not enable_budget_control:
            return
    
        for acc in self:
            if acc.account_type not in ['income', 'expense']:
                continue
            if getattr(acc, 'system_defined', False):
                continue
    
            if control_level == 'group' and not acc.chapter_group_id:
                raise ValidationError(_( 'Group is required!'))
    
    
            if control_level == 'sub_group' and not acc.account_chapter_id:
                raise ValidationError(_('Sub group is required!' ))
    
    
            if control_level == 'account' and (not acc.chapter_group_id or not acc.account_chapter_id):
                raise ValidationError(_('Group and Sub group is required' ))