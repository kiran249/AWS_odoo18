from odoo import api, fields, models, _
import json
from odoo.exceptions import ValidationError
from lxml import etree
from datetime import datetime

class BudgetPreparationL2(models.Model):
    _name = "budget.preparation.l2"
    _description = "Budget Preparation L2"
    _inherit = "mail.thread"

    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', store=True, readonly=True,default=lambda self: self.env.company)

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1",required=True)
    segment1_domain = fields.Char(compute="_compute_segment1_domain")
    
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_id = fields.Many2one(
        "account.account", 
        string="Account",
    context={'show_parent_account': True}
    )
    account_domain = fields.Char(compute="_compute_account_domain")
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    budget_preparation_l1_id = fields.Many2one('budget.preparation.l1', string="Budget Preparation")
    fiscal_year_id=fields.Many2one(related="budget_preparation_l1_id.preparation_id.fiscal_year_id")
    fy_planned_amount = fields.Monetary(string="FY Planned Amt")
    fy_requested_amount = fields.Monetary(string="FY Requested Amt")
   

    label_fy_planned_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_fy_requested_amount = fields.Char(compute='_compute_fy_labels', store=False)
    amount=fields.Monetary(string="Amount")
    year_type = fields.Selection([
        ('current', 'Current'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
        
    ],string="Year Type",required=True,default=lambda self: self.env.context.get('default_year_type'))
    
    y_minus_2_approved = fields.Monetary(string="FY-2")
    y_minus_2_actual = fields.Monetary(string="FY2")
    y_minus_1_approved = fields.Monetary(string="FY-1")
    
    label_y_minus_2_approved = fields.Char(compute="_compute_fy_labels")
    label_y_minus_2_actual = fields.Char(compute="_compute_fy_labels")
    label_y_minus_1_approved = fields.Char(compute="_compute_fy_labels")
    is_l1_proposed = fields.Boolean(string="L1 Additional")
    is_l2_proposed = fields.Boolean(string="L2 Additional")
    is_l3_proposed = fields.Boolean(string="L3 Additional")
    
    
    current_year_approved = fields.Monetary(string="Current Year Approved")
    plus_1_approved = fields.Monetary(string="FY+1 Approved")
    plus_2_approved = fields.Monetary(string="FY+2 Approved")
    procurement_amount = fields.Monetary(
        string="Procurement Amount",
        currency_field='currency_id',
    )
    commitment_amount = fields.Monetary(
        string="Commitment", currency_field='currency_id')
    obligation_amount = fields.Monetary(
        string="Obligations", currency_field='currency_id')

    # Previous-year amounts (year - 1)
    prev_commitment_amount = fields.Monetary(
        string="Previous Commitment", currency_field='currency_id')
    prev_obligation_amount = fields.Monetary(
        string="Previous Obligations", currency_field='currency_id')
    prev_procurement_amount = fields.Monetary(
        string="Previous Procurement", currency_field='currency_id')

    # Dynamic labels (current year)
    label_commitment_amount = fields.Char(compute="_compute_fy_labels")
    label_obligation_amount = fields.Char(compute="_compute_fy_labels")
    label_procurement_amount = fields.Char(compute="_compute_fy_labels")

    # Dynamic labels (previous year)
    label_prev_commitment_amount = fields.Char(compute="_compute_fy_labels")
    label_prev_obligation_amount = fields.Char(compute="_compute_fy_labels")
    label_prev_procurement_amount = fields.Char(compute="_compute_fy_labels")
    
    label_current_year_approved = fields.Char(compute="_compute_fy_labels")
    label_plus_1_approved = fields.Char(compute="_compute_fy_labels")
    label_plus_2_approved = fields.Char(compute="_compute_fy_labels")
    budget_ceiling_type_id=fields.Many2one(related="budget_preparation_l1_id.preparation_id.budget_ceiling_type_id",store=True,string="Ceiling Type")
    preparation_state = fields.Selection(
        related='budget_preparation_l1_id.preparation_id.state',
        string="Preparation Status",
        store=True,
        readonly=True,
    )
    
    @api.constrains(
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
    'budget_preparation_l1_id', 'year_type'
    )
    def _check_unique_segments_account(self):
        for rec in self:
    
            domain = [
                ('id', '!=', rec.id),
                ('budget_preparation_l1_id', '=', rec.budget_preparation_l1_id.id),
                ('year_type', '=', rec.year_type),   
                ('segment1', '=', rec.segment1.id),
                ('segment2', '=', rec.segment2.id),
                ('segment3', '=', rec.segment3.id),
                ('segment4', '=', rec.segment4.id),
                ('segment5', '=', rec.segment5.id),
                ('segment6', '=', rec.segment6.id),
                ('segment7', '=', rec.segment7.id),
                ('segment8', '=', rec.segment8.id),
                ('segment9', '=', rec.segment9.id),
                ('segment10', '=', rec.segment10.id),
            ]
    
            existing = self.search(domain, limit=1)
    
            if existing:
                raise ValidationError(_(
                    "A record already exists with the same Segment combination."
                ))
                
    
    # @api.constrains('segment1')
    # def _check_segment1_not_used(self):
    #     for rec in self:
    #         if not rec.segment1:
    #             continue
    
    #         current_prep = rec.budget_preparation_l1_id.preparation_id
    
    #         prep_exists = self.env['budget.preparation'].search([
    #             ('segment1', '=', rec.segment1.id),
    #             ('id', '!=', current_prep.id),
    #         ], limit=1)
    
    #         if prep_exists:
    #             raise ValidationError(
    #                 _("This Segment is already used in Budget Preparation %s")
    #                 % prep_exists.name
    #             )

    @api.constrains('segment1')
    def _check_segment1_not_used(self):
        for rec in self:
            if not rec.segment1:
                continue
    
            current_prep = rec.budget_preparation_l1_id.preparation_id
    
            prep_exists = self.env['budget.preparation'].search([
                ('segment1', '=', rec.segment1.id),
                ('fiscal_year_id', '=', current_prep.fiscal_year_id.id),
                ('budget_ceiling_type_id', '=', current_prep.budget_ceiling_type_id.id),
                ('id', '!=', current_prep.id),
            ], limit=1)
    
            if prep_exists:
                raise ValidationError(
                    _("This Segment is already used in Budget Preparation %s")
                    % prep_exists.name
                )
   
    
    
            
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)  
        year_type = self.env.context.get('default_year_type') or self.env.context.get('year_type')  
        if year_type:
            res['year_type'] = year_type  
        return res
        

    @api.depends('budget_preparation_l1_id.preparation_id.segment1')
    def _compute_segment1_domain(self):
        for rec in self:
            parent = rec.budget_preparation_l1_id.preparation_id.segment1
            if parent:
                rec.segment1_domain = str([
                    '|',
                    ('id', '=', parent.id),
                    ('id', 'child_of', parent.id),
                    ('block_entries', '=', False)
                ])
            else:
                rec.segment1_domain = str([('id', '=', False)])

    @api.depends('year_type')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            bp= rec.year_type
            year = None

            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            if bp == 'current':
                rec.label_fy_planned_amount   = _("%s Planned Amt",   year)     if year else _("FY Planned Amt")
                rec.label_fy_requested_amount = _("%s Requested Amt", year)     if year else _("FY Requested Amt")
                rec.label_y_minus_2_approved  = _("%s Approved",      year - 2) if year else _("Y-2 Approved")
                rec.label_y_minus_2_actual    = _("%s Actual",        year - 2) if year else _("Y-2 Actual")
                rec.label_y_minus_1_approved  = _("%s Approved",      year - 1) if year else _("Y-1 Approved")
                rec.label_current_year_approved = _("%s Amount",      year)     if year else _("Current Amount")
                rec.label_plus_1_approved     = _("%s Amount",        year + 1) if year else _("FY+1 Amount")
                rec.label_plus_2_approved     = _("%s Amount",        year + 2) if year else _("FY+2 Amount")
                rec.label_commitment_amount       = _("%s Commitment",  year)     if year else _("Commitment")
                rec.label_obligation_amount       = _("%s Obligations", year)     if year else _("Obligations")
                rec.label_procurement_amount      = _("%s Procurement", year)     if year else _("Procurement")
                rec.label_prev_commitment_amount  = _("%s Commitment",  year - 1) if year else _("Prev Commitment")
                rec.label_prev_obligation_amount  = _("%s Obligations", year - 1) if year else _("Prev Obligations")
                rec.label_prev_procurement_amount = _("%s Procurement", year - 1) if year else _("Prev Procurement")

            elif bp == 'plus_1':
                rec.label_fy_planned_amount   = _("%s Planned Amt",   year + 1) if year else _("FY Planned Amt")
                rec.label_fy_requested_amount = _("%s Requested Amt", year + 1) if year else _("FY Requested Amt")
                rec.label_y_minus_2_approved  = _("%s Approved",      year - 1) if year else _("Y-1 Approved")
                rec.label_y_minus_2_actual    = _("%s Actual",        year - 1) if year else _("Y-1 Actual")
                rec.label_y_minus_1_approved  = _("%s Approved",      year)     if year else _("FY Approved")
                rec.label_current_year_approved = _("%s Amount",      year + 1) if year else _("FY+1 Amount")
                rec.label_plus_1_approved     = _("%s Amount",        year + 2) if year else _("FY+2 Amount")
                rec.label_plus_2_approved     = _("%s Amount",        year + 3) if year else _("FY+3 Amount")
                rec.label_commitment_amount       = _("%s Commitment",  year + 1) if year else _("Commitment")
                rec.label_obligation_amount       = _("%s Obligations", year + 1) if year else _("Obligations")
                rec.label_procurement_amount      = _("%s Procurement", year + 1) if year else _("Procurement")
                rec.label_prev_commitment_amount  = _("%s Commitment",  year)     if year else _("Prev Commitment")
                rec.label_prev_obligation_amount  = _("%s Obligations", year)     if year else _("Prev Obligations")
                rec.label_prev_procurement_amount = _("%s Procurement", year)     if year else _("Prev Procurement")

            elif bp == 'plus_2':
                rec.label_fy_planned_amount   = _("%s Planned Amt",   year + 2) if year else _("FY Planned Amt")
                rec.label_fy_requested_amount = _("%s Requested Amt", year + 2) if year else _("FY Requested Amt")
                rec.label_y_minus_2_approved  = _("%s Approved",      year)     if year else _("FY Approved")
                rec.label_y_minus_2_actual    = _("%s Actual",        year)     if year else _("FY Actual")
                rec.label_y_minus_1_approved  = _("%s Approved",      year + 1) if year else _("FY+1 Approved")
                rec.label_current_year_approved = _("%s Amount",      year + 2) if year else _("FY+2 Amount")
                rec.label_plus_1_approved     = _("%s Amount",        year + 3) if year else _("FY+3 Amount")
                rec.label_plus_2_approved     = _("%s Amount",        year + 4) if year else _("FY+4 Amount")
                rec.label_commitment_amount       = _("%s Commitment",  year + 2) if year else _("Commitment")
                rec.label_obligation_amount       = _("%s Obligations", year + 2) if year else _("Obligations")
                rec.label_procurement_amount      = _("%s Procurement", year + 2) if year else _("Procurement")
                rec.label_prev_commitment_amount  = _("%s Commitment",  year + 1) if year else _("Prev Commitment")
                rec.label_prev_obligation_amount  = _("%s Obligations", year + 1) if year else _("Prev Obligations")
                rec.label_prev_procurement_amount = _("%s Procurement", year + 1) if year else _("Prev Procurement")

            else:
                rec.label_fy_planned_amount   = _("FY Planned Amt")
                rec.label_fy_requested_amount = _("FY Requested Amt")
                rec.label_y_minus_2_approved  = _("Y-2 Approved")
                rec.label_y_minus_2_actual    = _("Y-2 Actual")
                rec.label_y_minus_1_approved  = _("Y-1 Approved")
                rec.label_current_year_approved = _("Current Approved")
                rec.label_plus_1_approved     = _("FY+1 Approved")
                rec.label_plus_2_approved     = _("FY+2 Approved")
                rec.label_commitment_amount       = _("Commitment")
                rec.label_obligation_amount       = _("Obligations")
                rec.label_procurement_amount      = _("Procurement")
                rec.label_prev_commitment_amount  = _("Prev Commitment")
                rec.label_prev_obligation_amount  = _("Prev Obligations")
                rec.label_prev_procurement_amount = _("Prev Procurement")
            


    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)] 
            rec.account_chapter_domain = json.dumps(domain)
            
            
    # @api.model
    # def default_get(self, fields_list):
    #     res = super().default_get(fields_list)
    #     parent_account_id = self.env.context.get('parent_account_id')
    #
    #     if parent_account_id:
    #         account = self.env['account.account'].browse(parent_account_id)
    #
    #         if account.account_type != 'view':
    #             res['account_id'] = account.id
    #
    #     return res
    
    
    # @api.depends('budget_preparation_l1_id.account_id', 'company_id')
    # def _compute_account_domain(self):
    #     for rec in self:
    #         domain = []
    
    #         parent = rec.budget_preparation_l1_id.with_context(show_parent_account=True).sudo().account_id
    #         account_id=self.env['account.account'].browse(parent.id)
               
    #         if parent:  
    #             Account = self.env['account.account'].sudo()  
    #             if parent.account_type == 'view':
    #                 child_accounts = Account.with_context(show_parent_account=True).sudo().search([
    #                     ('id', 'child_of', parent.id),
    #                     ('id', '=', parent.id),
    #                     ('account_type','!=','view')
    #                     # ('company_ids', 'in', [rec.company_id.id])
    #                 ])                   
    #                 domain = [('id', 'in', child_accounts.ids)]   
    #             else:
    #                 domain = [('id', '=', parent.id)]            
    #         rec.account_domain = json.dumps(domain)


    @api.depends('budget_preparation_l1_id.account_id', 'company_id', 'budget_ceiling_type_id')
    def _compute_account_domain(self):
        ICP = self.env['ir.config_parameter'].sudo()
        cfg_level = int(ICP.get_param('tbip_budget_control.coa_level') or 0)
        cfg_policy = ICP.get_param('tbip_budget_control.coa_child_policy')
        has_coa_level = 'coa_level' in self.env['account.account']._fields

        for rec in self:
            domain = []
            parent = rec.budget_preparation_l1_id.with_context(show_parent_account=True).sudo().account_id
            account_id = self.env['account.account'].browse(parent.id)

            if has_coa_level and cfg_level:
                if cfg_policy == 'allow_child':
                    domain = [('coa_level', '>=', cfg_level)]
                else:
                    domain = [('coa_level', '=', cfg_level)]
                if parent:
                    domain += [('id', 'child_of', parent.id)]

                
            elif parent:
                Account = self.env['account.account'].sudo()
                if parent.account_type == 'view':
                    child_accounts = Account.with_context(show_parent_account=True).sudo().search([
                        ('id', 'child_of', parent.id),
                        ('account_type', '!=', 'view'),
                    ])
                    domain = [('id', 'in', child_accounts.ids)]
                else:
                    domain = [('id', '=', parent.id)]
            if rec.budget_ceiling_type_id and \
                    rec.budget_ceiling_type_id.type != 'capital_expenditure':
                domain += [('budget_category', '=', 'recurrent')]        

            rec.account_domain = json.dumps(domain)
            
    
    
    
    # @api.constrains(
    #     'segment1', 'segment2', 'segment3', 'segment4', 'segment5', 
    #     'segment6', 'segment7', 'segment8', 'segment9', 'segment10', 'account_id'
    # )
    # def _check_unique_segments_account(self):
    #     for rec in self:
    #
    #         domain = [
    #             ('id', '!=', rec.id),
    #             ('account_id', '=', rec.account_id.id),
    #             ('segment1', '=', rec.segment1.id),
    #             ('segment2', '=', rec.segment2.id),
    #             ('segment3', '=', rec.segment3.id),
    #             ('segment4', '=', rec.segment4.id),
    #             ('segment5', '=', rec.segment5.id),
    #             ('segment6', '=', rec.segment6.id),
    #             ('segment7', '=', rec.segment7.id),
    #             ('segment8', '=', rec.segment8.id),
    #             ('segment9', '=', rec.segment9.id),
    #             ('segment10', '=', rec.segment10.id),
    #         ]
    #         existing = self.search(domain)
    #         if existing:
    #             raise ValidationError(_("A record with the same segments and account already exists."))
            
            
    
    @api.constrains('fy_requested_amount', 'budget_preparation_l1_id')
    def _check_requested_amount(self):
        for rec in self:
            if not rec.budget_preparation_l1_id:
                continue

            total_requested = sum(
                self.search([
                    ('budget_preparation_l1_id', '=', rec.budget_preparation_l1_id.id)
                ]).mapped('fy_requested_amount')
            )

            planned_amount = rec.budget_preparation_l1_id.fy_planned_amount

            if total_requested > planned_amount:
                raise ValidationError(
                    _("The total requested amount cannot exceed the planned amount!")
                    
                )
    
    @api.onchange('budget_preparation_l1_id')
    def _onchange_budget_preparation_l1_id(self):
        l1 = self.budget_preparation_l1_id._origin or self.budget_preparation_l1_id
    
        if l1:
            self.segment1 = l1.preparation_id.segment1
            # self.account_id = l1.account_id
                
                
                 
                

class AdditionalDetails(models.Model):
    _name = "additional.details"
    _description = "Additional Details"

    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True
    )

    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        readonly=True
    )

    budget_preparation_l1_id = fields.Many2one(
        'budget.preparation.l1',
        string="Budget Preparation (L1)"
    )
    
    budget_preparation_id = fields.Many2one(
        'budget.preparation',
        string="Budget Preparation (L2)"
    )

    fiscal_year_id = fields.Many2one(
        related="budget_preparation_id.fiscal_year_id"
    )

    year_type = fields.Selection([
        ('current', 'Current'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
    ], required=True)

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment1_domain = fields.Char(compute="_compute_segment1_domain")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    account_id = fields.Many2one(
        'account.account',
        string="Account",context={'show_parent_account': True}
    )
    account_domain = fields.Char(compute="_compute_account_domain")

    

    # Approved Fields
    current_year_approved = fields.Monetary(string="Current Year Requested")
    plus_1_approved = fields.Monetary(string="FY+1 Requested")
    plus_2_approved = fields.Monetary(string="FY+2 Requested")
    
    current_year_approved_final = fields.Monetary(string="Current Year Approved")
    plus_1_approved_final = fields.Monetary(string="FY+1 Approved")
    plus_2_approved_final = fields.Monetary(string="FY+2 Approved")
    
    label_current_year_approved_final = fields.Char(compute="_compute_fy_labels")
    label_plus_1_approved_final = fields.Char(compute="_compute_fy_labels")
    label_plus_2_approved_final = fields.Char(compute="_compute_fy_labels")

    # Dynamic Labels
    label_current_year_approved = fields.Char(
        compute="_compute_fy_labels"
    )
    label_plus_1_approved = fields.Char(
        compute="_compute_fy_labels"
    )
    label_plus_2_approved = fields.Char(
        compute="_compute_fy_labels"
    )
    is_selected = fields.Boolean(string="Select", default=False)

    @api.depends('year_type', 'fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            bp = rec.year_type
            year = None

            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            if bp == 'current':
                rec.label_current_year_approved       = _("%s Requested Amount", year)     if year else _("FY Requested Amount")
                rec.label_plus_1_approved             = _("%s Requested Amount", year + 1) if year else _("FY+1 Requested Amount")
                rec.label_plus_2_approved             = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_current_year_approved_final = _("%s Approved Amount",  year)     if year else _("FY Approved Amount")
                rec.label_plus_1_approved_final       = _("%s Approved Amount",  year + 1) if year else _("FY+1 Approved Amount")
                rec.label_plus_2_approved_final       = _("%s Approved Amount",  year + 2) if year else _("FY+2 Approved Amount")

            elif bp == 'plus_1':
                rec.label_current_year_approved       = _("%s Requested Amount", year + 1) if year else _("FY+1 Requested Amount")
                rec.label_plus_1_approved             = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_plus_2_approved             = _("%s Requested Amount", year + 3) if year else _("FY+3 Requested Amount")
                rec.label_current_year_approved_final = _("%s Approved Amount",  year + 1) if year else _("FY+1 Approved Amount")
                rec.label_plus_1_approved_final       = _("%s Approved Amount",  year + 2) if year else _("FY+2 Approved Amount")
                rec.label_plus_2_approved_final       = _("%s Approved Amount",  year + 3) if year else _("FY+3 Approved Amount")

            elif bp == 'plus_2':
                rec.label_current_year_approved       = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_plus_1_approved             = _("%s Requested Amount", year + 3) if year else _("FY+3 Requested Amount")
                rec.label_plus_2_approved             = _("%s Requested Amount", year + 4) if year else _("FY+4 Requested Amount")
                rec.label_current_year_approved_final = _("%s Approved Amount",  year + 2) if year else _("FY+2 Approved Amount")
                rec.label_plus_1_approved_final       = _("%s Approved Amount",  year + 3) if year else _("FY+3 Approved Amount")
                rec.label_plus_2_approved_final       = _("%s Approved Amount",  year + 4) if year else _("FY+4 Approved Amount")

            else:
                rec.label_current_year_approved       = _("Current Requested")
                rec.label_plus_1_approved             = _("FY+1 Requested")
                rec.label_plus_2_approved             = _("FY+2 Requested")
                rec.label_current_year_approved_final = _("Current Approved")
                rec.label_plus_1_approved_final       = _("FY+1 Approved")
                rec.label_plus_2_approved_final       = _("FY+2 Approved")
                    
    
    
    @api.depends('budget_preparation_id.segment1')
    def _compute_segment1_domain(self):
        for rec in self:
            # Try budget_preparation_id first, fallback to l1
            parent = rec.budget_preparation_id.segment1 or \
                    rec.budget_preparation_l1_id.preparation_id.segment1
            if parent:
                rec.segment1_domain = str([
                    '|',
                    ('id', '=', parent.id),
                    ('id', 'child_of', parent.id),
                    ('block_entries', '=', False)
                ])
            else:
                rec.segment1_domain = str([('id', '=', False)])
    
    # @api.depends('budget_preparation_l1_id.preparation_id.segment1')
    # def _compute_segment1_domain(self):
    #     for rec in self:
    #         parent = rec.budget_preparation_l1_id.preparation_id.segment1
    #         if parent:
    #             rec.segment1_domain = str([
    #                 '|',
    #                 ('id', '=', parent.id),
    #                 ('id', 'child_of', parent.id),
    #                 ('block_entries', '=', False)
    #             ])
    #         else:
    #             rec.segment1_domain = str([('id', '=', False)])
                
                
    @api.depends('budget_preparation_id', 'budget_preparation_l1_id.account_id', 'company_id')
    def _compute_account_domain(self):
        for rec in self:
            # If linked to l1, restrict to l1's account children
            if rec.budget_preparation_l1_id:
                parent = rec.budget_preparation_l1_id.with_context(
                    show_parent_account=True
                ).sudo().account_id

                if parent:
                    Account = self.env['account.account'].sudo()
                    if parent.account_type == 'view':
                        child_accounts = Account.with_context(
                            show_parent_account=True
                        ).search([
                            ('id', 'child_of', parent.id),
                            ('id', '!=', parent.id),
                            ('account_type', '!=', 'view'),
                        ])
                        rec.account_domain = json.dumps([('id', 'in', child_accounts.ids)])
                    else:
                        rec.account_domain = json.dumps([('id', '=', parent.id)])
                    continue

            # Linked directly to budget.preparation — no account restriction
            rec.account_domain = json.dumps([('deprecated', '=', False)])
    
    
    # @api.depends('budget_preparation_l1_id.account_id', 'company_id')
    # def _compute_account_domain(self):
    #     for rec in self:
    #         domain = []
    
    #         parent = rec.budget_preparation_l1_id.with_context(show_parent_account=True).sudo().account_id
    #         account_id=self.env['account.account'].browse(parent.id)
               
    #         if parent:  
    #             Account = self.env['account.account'].sudo()  
    #             if parent.account_type == 'view':
    #                 child_accounts = Account.with_context(show_parent_account=True).sudo().search([
    #                     ('id', 'child_of', parent.id),
    #                     ('id', '!=', parent.id),
    #                     ('account_type','!=','view')
    #                     # ('company_ids', 'in', [rec.company_id.id])
    #                 ])                   
    #                 domain = [('id', 'in', child_accounts.ids)]   
    #             else:
    #                 domain = [('id', '=', parent.id)]            
    #         rec.account_domain = json.dumps(domain)
            
            
    
    @api.constrains(
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
    'budget_preparation_l1_id', 'year_type'
    )
    def _check_unique_segments_account(self):
        for rec in self:
    
            domain = [
                ('id', '!=', rec.id),
                ('budget_preparation_l1_id', '=', rec.budget_preparation_l1_id.id),
                ('year_type', '=', rec.year_type),   
                ('segment1', '=', rec.segment1.id),
                ('segment2', '=', rec.segment2.id),
                ('segment3', '=', rec.segment3.id),
                ('segment4', '=', rec.segment4.id),
                ('segment5', '=', rec.segment5.id),
                ('segment6', '=', rec.segment6.id),
                ('segment7', '=', rec.segment7.id),
                ('segment8', '=', rec.segment8.id),
                ('segment9', '=', rec.segment9.id),
                ('segment10', '=', rec.segment10.id),
            ]
    
            existing = self.search(domain, limit=1)
    
            if existing:
                raise ValidationError(_(
                    "A record already exists with the same Segment combination."
                ))
                
    
    
                    
                
                
    
   