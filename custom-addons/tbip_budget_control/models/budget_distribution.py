from odoo import api, fields, models, _
import json
from odoo.exceptions import ValidationError


class BudgetDistribution(models.Model):
    _name = "budget.distribution"
    _description = "Budget Line"

    name = fields.Char(compute='_compute_line_name')
    analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account')
    # general_budget_id = fields.Many2one('account.budget.post', 'Budgetary Position')
    date_from = fields.Date('Start Date')
    date_to = fields.Date('End Date')
    paid_date = fields.Date('Paid Date')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    planned_amount = fields.Monetary(
        'Planned Amount', required=False,
        help="Amount you plan to earn/spend. Record a positive amount if it is a revenue and a negative amount if it is a cost.")
    practical_amount = fields.Monetary(
        compute='_compute_practical_amount', string='Practical Amount', help="Amount really earned/spent.")
    theoritical_amount = fields.Monetary(
        compute='_compute_theoritical_amount', string='Theoretical Amount',
        help="Amount you are supposed to have earned/spent at this date.")
    percentage = fields.Float(
        compute='_compute_percentage', string='Achievement',
        help="Comparison between practical and theoretical amount. This measure tells you if you are below or over budget.")
    company_id = fields.Many2one(related='budget_id.company_id', comodel_name='res.company',
        string='Company', store=True, readonly=True)
    crossovered_budget_state = fields.Selection(related='budget_id.state', string='Budget State', store=True, readonly=True)
    # general_budget_id = fields.Many2one(
    #     'account.budget.post', 
    #     'Budgetary Position',
    #     domain=lambda self: [('company_id', '=', self.env.company.id)]
    # )
    
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    approved_amount = fields.Monetary(
        string="Approved",
        currency_field="currency_id",
        
    )
    requested_amount = fields.Monetary(
        string="Requested",
        currency_field="currency_id",
        
    )
    revised_amount = fields.Monetary(
        string="Revised",
        currency_field="currency_id",
        
    )
    adjustment_amount = fields.Monetary(
        string="Adjustment",
        currency_field="currency_id",
        
    )
    pbs_budget_line=fields.Char("PBS Budget Line")
    available_balance = fields.Monetary(
        string="Available Balance",
        currency_field="currency_id",
        
    )
    allocated_vs_budget_amount = fields.Monetary(
        string="Allocated vs Budget",
        currency_field="currency_id",
        
    )
    account_id = fields.Many2one(
        "account.account", 
        string="Account"
    )

    # account_domain = fields.Char(string="Account Domain",compute="_compute_account_domain",store=False)
    group_id = fields.Many2one(
        "account.group",
        string="Account Group",
        store=True
    )
    
    #new fields
    budget_id=fields.Many2one('budget.budget',string="Budget",ondelete='cascade', index=True)
    # account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_chapter_id=fields.Many2one('account.chapter',string="Group")
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    account_group_domain = fields.Char(compute='_compute_account_group_domain', store=False)

    budget_line_ids = fields.One2many(
    'budget.lines',
    'budget_distribution_id',
    string='Budget Lines')
    
    
    

    @api.constrains(
        'account_id', 'account_chapter_id', 'account_sub_chapter_id',
        'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
        'segment6', 'segment7', 'segment8', 'segment9', 'segment10'
    )
    def _check_duplicate_segments_and_accounts(self):
        for rec in self:
            domain = [('id', '!=', rec.id)]
    
           
            if rec.account_id:
                domain.append(('account_id', '=', rec.account_id.id))
            else:
                domain.append(('account_id', '=', False))
    
            if rec.account_chapter_id:
                domain.append(('account_chapter_id', '=', rec.account_chapter_id.id))
            else:
                domain.append(('account_chapter_id', '=', False))
    
            if rec.account_sub_chapter_id:
                domain.append(('account_sub_chapter_id', '=', rec.account_sub_chapter_id.id))
            else:
                domain.append(('account_sub_chapter_id', '=', False))
    
            
            for i in range(1, 11):
                seg_field = f'segment{i}'
                seg_value = getattr(rec, seg_field)
                domain.append((seg_field, '=', seg_value.id if seg_value else False))
    
            
            if rec.budget_id:
                domain.append(('budget_id', '=', rec.budget_id.id))
    
            
            duplicate = self.search_count(domain)
            if duplicate:
                raise ValidationError(_(
                    "A budget line combination already exists."
                ))
    
    @api.depends('account_id')
    def _compute_account_group_domain(self):
        Chapter = self.env['account.chapter']

        # OLD logic → parent chapters
        parent_ids = Chapter.search([]).mapped('parent_id.id')

        for rec in self:
            domain = []

            domain.append(('id', 'in', parent_ids))

            if rec.account_id:
                domain.append(('id', 'in', rec.account_id.chapter_group_id.ids))

            rec.account_group_domain = json.dumps(domain)
    
    @api.depends('account_chapter_id', 'account_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            domain = []

            if not rec.account_id and not rec.account_chapter_id:
                domain = [('id', '=', False)]

            else:
                if rec.account_id:
                    domain.append(('id', 'in', rec.account_id.account_chapter_id.ids))

                if rec.account_chapter_id:
                    domain.append(('parent_id', '=', rec.account_chapter_id.id))

            rec.account_chapter_domain = json.dumps(domain)
            
            
    
    @api.onchange('account_chapter_id')
    def _onchange_account_chapter_id(self):
        if not self.account_chapter_id:
            self.account_sub_chapter_id = False
        elif self.account_sub_chapter_id and self.account_sub_chapter_id.parent_id != self.account_chapter_id:
            self.account_sub_chapter_id = False


    
    @api.depends('account_sub_chapter_id', 'account_chapter_id')
    def _compute_account_domain(self):   
        def get_all_child_chapters(chapter):
            all_children = chapter.child_ids
            for child in chapter.child_ids:
                all_children |= get_all_child_chapters(child)
            return all_children
    
        for rec in self:
            allowed_accounts = self.env['account.account']
    
            if rec.account_sub_chapter_id:
                allowed_accounts = rec.account_sub_chapter_id.account_ids
    
            elif rec.account_chapter_id:
                chapters = rec.account_chapter_id | get_all_child_chapters(rec.account_chapter_id)
                allowed_accounts = chapters.mapped('account_ids')
    
            excluded_accounts = allowed_accounts.filtered(lambda acc: not (acc.system_defined or acc.control_account))   
            rec.account_domain = str([('id', 'in', excluded_accounts.ids)])

            
            
    
    

    @api.onchange("account_id")
    def _onchange_account_id(self):
        for line in self:
            if line.account_id:
                line.group_id = line.account_id.group_id
            else:
                line.group_id = False


    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user for budget lines."""
        res = super().default_get(fields_list)
        user = self.env.user

        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res
    
    def _compute_line_name(self):
        #just in case someone opens the budget line in form view
        for line in self:
            computed_name = line.budget_id.name
            # if line.general_budget_id:
            #     computed_name += ' - ' + line.general_budget_id.name
            if line.analytic_account_id:
                computed_name += ' - ' + line.analytic_account_id.name
            line.name = computed_name
            
    # def _compute_practical_amount(self):
    #     for line in self:
    #         acc_ids = line.general_budget_id.account_ids.ids
    #         date_to = line.date_to
    #         date_from = line.date_from
    #         if line.analytic_account_id.id:
    #             analytic_line_obj = self.env['account.analytic.line']
    #             domain = [('account_id', '=', line.analytic_account_id.id),
    #                       ('date', '>=', date_from),
    #                       ('date', '<=', date_to),
    #                       ]
    #             if acc_ids:
    #                 domain += [('general_account_id', 'in', acc_ids)]

    #             where_query = analytic_line_obj._where_calc(domain)
    #             analytic_line_obj._apply_ir_rules(where_query, 'read')
    #             from_string, from_params = where_query.from_clause
    #             where_string, where_params = where_query.where_clause
    #             from_clause, where_clause, where_clause_params = from_string, where_string, from_params + where_params

    #             select = "SELECT SUM(amount) from " + from_clause + " where " + where_clause

    #         else:
    #             aml_obj = self.env['account.move.line']
    #             domain = [('account_id', 'in',
    #                        line.general_budget_id.account_ids.ids),
    #                       ('date', '>=', date_from),
    #                       ('date', '<=', date_to)
    #                       ]
    #             where_query = aml_obj._where_calc(domain)
    #             aml_obj._apply_ir_rules(where_query, 'read')
    #             from_string, from_params = where_query.from_clause
    #             where_string, where_params = where_query.where_clause
    #             from_clause, where_clause, where_clause_params = from_string, where_string, from_params + where_params

    #             select = "SELECT sum(credit)-sum(debit) from " + from_clause + " where " + where_clause

    #         self.env.cr.execute(select, where_clause_params)
    #         line.practical_amount = self.env.cr.fetchone()[0] or 0.0

    def _compute_theoritical_amount(self):
        # beware: 'today' variable is mocked in the python tests and thus, its implementation matter
        today = fields.Date.today()
        for line in self:
            if line.paid_date:
                if today <= line.paid_date:
                    theo_amt = 0.00
                else:
                    theo_amt = line.planned_amount
            else:
                line_timedelta = line.date_to - line.date_from
                elapsed_timedelta = today - line.date_from

                if elapsed_timedelta.days < 0:
                    # If the budget line has not started yet, theoretical amount should be zero
                    theo_amt = 0.00
                elif line_timedelta.days > 0 and today < line.date_to:
                    # If today is between the budget line date_from and date_to
                    theo_amt = (elapsed_timedelta.total_seconds() / line_timedelta.total_seconds()) * line.planned_amount
                else:
                    theo_amt = line.planned_amount
            line.theoritical_amount = theo_amt

    def _compute_percentage(self):
        for line in self:
            if line.theoritical_amount != 0.00:
                line.percentage = float((line.practical_amount or 0.0) / line.theoritical_amount)
            else:
                line.percentage = 0.00
                
    # def action_open_budget_entries(self):
    #     self.ensure_one()
    
    #     domain = [
    #         ('date', '>=', self.date_from),
    #         ('date', '<=', self.date_to),
    #     ]
    
    
    #     if self.analytic_account_id:
    #         # For analytic lines
    #         domain.append(('account_id', '=', self.analytic_account_id.id))
    #     if any([self.analytic_account_id]): #, self.organisation_id, self.program_id, self.location_id, self.source_of_fund_id
   
    #         action = self.env['ir.actions.act_window']._for_xml_id(
    #             'analytic.account_analytic_line_action_entries'
    #         )
    
    #         if self.general_budget_id:
    #             domain.append(('general_account_id', 'in', self.general_budget_id.account_ids.ids))
    #     else:
    #         # For journal entries (account.move.line)
    #         action = self.env['ir.actions.act_window']._for_xml_id(
    #             'account.action_account_moves_all_a'
    #         )
    
    #         if self.general_budget_id:
    #             domain.append(('account_id', 'in', self.general_budget_id.account_ids.ids))
    
    #     action['domain'] = domain
    #     return action