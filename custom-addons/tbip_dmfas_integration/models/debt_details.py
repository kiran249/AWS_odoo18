from odoo import models, fields, api, _

import re
import base64
import io

from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval
from odoo.tools import float_compare

from odoo.exceptions import UserError,ValidationError

class DebtDetails(models.Model):
    _name = 'debt.details'
    _description =  'Debt Details'

    _inherit = ['mail.thread', 'mail.activity.mixin']


    name = fields.Char(required=True,string="Loan ID",translate=True)
    currency_id = fields.Many2one('res.currency')
    interest_rate = fields.Float(tracking=True)
    maturity_date = fields.Date()
    disbursement_date = fields.Date(string="Agreed Disbursement Date")
    loan_status = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('disbursed', 'Disbursed'),
    ], string="Loan Status", default='draft', tracking=True)
    loan_category = fields.Selection([
        ('local', 'Local'),
        ('external', 'External'),
    ], string="Loan Category")
    
    loan_start_date = fields.Date(string="Loan Start Date", tracking=True)
    loan_end_date = fields.Date(string="Loan End Date", tracking=True)
    partner_id = fields.Many2one('res.partner',string="Creditor/Lender", domain="[('is_lending_agencies', '=', True)]")
    partnership_type = fields.Selection(
        related="partner_id.partnership_type",tracking=True)
    fund_type = fields.Selection([('other', 'Other'),], tracking=True)
    exchange_rate = fields.Selection([
        ('average', 'Average'),
        ('disbursement_date', 'Disbursement Date')
    ], tracking=True)

    schedule_ids = fields.One2many(
        'debt.commitment.schedule', 'debt_detail_id', string="Debt Schedules")
    deposit_ids = fields.One2many(
        'debt.commitment.deposit.notification', 'debt_detail_id',
        string="Deposit Notifications",domain=[('state', '=', 'processed')])
    
    payment_request_ids = fields.One2many(
        'debt.commitment.payment.request', 'debt_detail_id',
        string="Repayments")
    deposit_amount = fields.Monetary(
        compute='_compute_deposit_amount', store=True,
        currency_field='currency_id')
    loan_amount = fields.Monetary(compute='_compute_loan_amount', store=True,currency_field='currency_id')
    outstanding_principle_balance = fields.Monetary(
        compute='_compute_outstanding_balance', store=True,
        currency_field='currency_id', tracking=True)
    outstanding_interest_balance = fields.Monetary(
        compute='_compute_outstanding_balance', store=True,
        currency_field='currency_id', tracking=True)


    
    
    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')
    

    deposit_count = fields.Integer(compute='_compute_deposit_count')

    @api.depends('deposit_ids')
    def _compute_deposit_count(self):
        for rec in self:
            rec.deposit_count = len(rec.deposit_ids)

    def action_view_deposits(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Deposit Notifications'),
            'res_model': 'debt.commitment.deposit.notification',
            'view_mode': 'list,form',
            'domain': [('debt_detail_id', '=', self.id),('state', '=', 'processed')],
            'context': {'create': False},
        }
    

    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user."""
        res = super().default_get(fields_list)
        user = self.env.user

        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
        
    def action_activate(self):
        for rec in self:
            if not rec.segment2:
                raise UserError(_("Source of Fund is required to activate loan '%s'.") % rec.name)
            rec.loan_status = 'active'
        return True

    @api.constrains('loan_status', 'segment2')
    def _check_source_of_fund_required(self):
        for rec in self:
            if rec.loan_status == 'active' and not rec.segment2:
                raise ValidationError(_("Source of Fund is required when the loan is Active."))
    
    @api.depends('schedule_ids.due_principal_amount')
    def _compute_loan_amount(self):
        for rec in self:
            total = sum(rec.schedule_ids.mapped('due_principal_amount'))
            rec.loan_amount = total

    @api.depends('deposit_ids.deposit_amount', 'deposit_ids.state')
    def _compute_deposit_amount(self):
        for rec in self:
            rec.deposit_amount = sum(
                rec.deposit_ids.filtered(lambda d: d.state == 'processed')
                .mapped('deposit_amount'))
            
    @api.depends('deposit_amount',
                 'schedule_ids.due_interest_amount',
                 'payment_request_ids.principal_amount',
                 'payment_request_ids.interest_amount',
                 'payment_request_ids.payment_status')
    def _compute_outstanding_balance(self):
        for rec in self:
            paid = rec.payment_request_ids.filtered(
                lambda p: p.payment_status in ('paid', 'in_payment'))
            principal_paid = sum(paid.mapped('principal_amount'))
            interest_paid = sum(paid.mapped('interest_amount'))
            total_interest = sum(rec.schedule_ids.mapped('due_interest_amount'))

            rec.outstanding_principle_balance = rec.loan_amount - principal_paid
            rec.outstanding_interest_balance = total_interest - interest_paid

    def _update_disbursed_status(self):
        """Active -> Disbursed once processed deposits cover the whole loan amount."""
        for loan in self:
            if loan.loan_status != 'active' or not loan.loan_amount:
                continue
            deposits = self.env['debt.commitment.deposit.notification'].sudo().search([
                ('debt_detail_id', '=', loan.id),
                ('state', '=', 'processed'),
            ])
            total = sum(deposits.mapped('deposit_amount'))
            if float_compare(total, loan.loan_amount, precision_digits=2) >= 0:
                loan.sudo().write({'loan_status': 'disbursed'})

    @api.model
    def _get_or_create_from_ref(self, ref, vals=None):
        """Return the debt.details record for this Loan ID, creating it if missing."""
        ref = (ref or '').strip()
        if not ref:
            return self.browse()
        Details = self.sudo()
        rec = Details.search([('name', '=', ref)], limit=1)
        if not rec:
            rec = Details.create({'name': ref, **(vals or {})})
        return rec
    

    @api.model
    def _find_from_ref(self, ref):
        """Find the master for a Loan ID, never create."""
        ref = (ref or '').strip()
        return self.sudo().search([('name', '=', ref)], limit=1) if ref else self.browse()

