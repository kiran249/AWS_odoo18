from odoo import models, fields, api, _
from odoo.exceptions import UserError,ValidationError
from lxml import etree
import json
from datetime import timedelta
from dateutil.relativedelta import relativedelta

class BudgetBudget(models.Model):
    _name = 'budget.budget'
    _description = 'Budget'
    _inherit = ['mail.thread']


    name = fields.Char(string='Budget Name', required=True)
    user_id = fields.Many2one('res.users', 'Responsible', default=lambda self: self.env.user)
    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('cancel', 'Cancelled'),
        ('approved', 'Approved'),
        ('validate', 'Validated'),
        ('done', 'Done')
        ], 'Status', default='draft', index=True, required=True, readonly=True, copy=False, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        domain=lambda self: [('state', '=', 'open'), ('company_id', '=', self.env.company.id)],
        tracking=True
    )
    budget_distribution_ids = fields.One2many('budget.distribution', 'budget_id', string='Budget Distribution')
    budget_line_ids = fields.One2many('budget.lines', 'budget_id', string='Budget Lines')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    show_account_chapter = fields.Boolean(compute='_compute_visibility_fields', store=False)
    show_account_sub_chapter = fields.Boolean(compute='_compute_visibility_fields', store=False)
    show_account = fields.Boolean(compute='_compute_visibility_fields', store=False)
    purchase_installed = fields.Boolean(
        compute="_compute_purchase_installed",
        store=False
    )
    allocation_groups_json = fields.Char(compute="_compute_allocation_groups_json")
    allocation_period_row_col_count = fields.Integer(compute="_compute_allocation_period_row_col_count")
    
    _ALLOCATION_COLS = ["date_from", "date_to"]
    
    
    @api.depends()
    def _compute_allocation_period_row_col_count(self):
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
    
        visible_segments = 0
        for i in range(1, 11):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', f'segment{i}')], limit=1
            )
            if plan and plan in company_allowed_plans:
                visible_segments += 1
    
        for rec in self:
            # account_chapter + account_sub_chapter + account
            # + visible segments
            # + approved_amount + planned_amount
            rec.allocation_period_row_col_count = 3 + visible_segments + 2
    
    
    @api.depends()
    def _compute_allocation_groups_json(self):
        for rec in self:
            rec.allocation_groups_json = json.dumps([
                {
                    "label": "Allocation Period",
                    "columns": self._ALLOCATION_COLS
                }
            ])
    
    @api.depends()
    def _compute_purchase_installed(self):
        module = self.env['ir.module.module'].sudo().search([
            ('name', '=', 'purchase'),
            ('state', '=', 'installed')
        ], limit=1)
        print("----------------------------purchase module", module)
        for rec in self:
            rec.purchase_installed = bool(module)
    
    # cash_plan_ids = fields.One2many('cash.plan', 'budget_id', string='Cash Plan Lines')
    
    # validate_label = fields.Char(compute="_compute_tier_labels")
    # reject_label = fields.Char(compute="_compute_tier_labels")
    # forward_label = fields.Char(compute="_compute_tier_labels")
    # return_label = fields.Char(compute="_compute_tier_labels")
    
    
    
    # def _compute_tier_labels(self):
    #     user = self.env.user
    #
    #     for record in self:
    #         reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
    #
    #
    #         tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id
    #
    #
    #         if tier_def:
    #             record.validate_label = tier_def.validate_button_label or "Validate"
    #             record.reject_label = tier_def.reject_button_label or "Reject"
    #             record.forward_label = tier_def.forward_button_label or "Forward"
    #             record.return_label = tier_def.return_button_label or "Return"
    #         else:
    #             record.validate_label = "Validate"
    #             record.reject_label = "Reject"
    #             record.forward_label = "Forward"
    #             record.return_label = "Return"



    
    def action_budget_confirm(self):
        self.write({'state': 'approved'})

    def action_budget_draft(self):
        self.write({'state': 'draft'})

    def action_budget_validate(self):
        self.write({'state': 'validate'})

    def action_budget_cancel(self):
        self.write({'state': 'cancel'})

    def action_budget_done(self):
        self.write({'state': 'done'})

    @api.depends()
    def _compute_visibility_fields(self):
        IrConfig = self.env['ir.config_parameter'].sudo()
        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control')
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level
        enable = enable_budget_control in ['1', True, 'True']
        for rec in self:
            if not enable:
                rec.show_account_chapter = True
                rec.show_account_sub_chapter = False
                rec.show_account = False
                continue
            if control_level == 'group':
                rec.show_account_chapter = True
                rec.show_account_sub_chapter = False
                rec.show_account = False
            elif control_level == 'sub_group':
                rec.show_account_chapter = True
                rec.show_account_sub_chapter = True
                rec.show_account = False
            elif control_level == 'account':
                rec.show_account_chapter = True
                rec.show_account_sub_chapter = True
                rec.show_account = True

    def _intervals_from_fiscal(self, fiscal, allocation_type):
        periods = fiscal.period_ids
        if not periods:
            return []
        intervals = []
        if allocation_type == 'month':
            for p in periods:
                intervals.append((p.date_from, p.date_to))
        elif allocation_type == 'quarter':
            for i in range(0, len(periods), 3):
                group = periods[i:i+3]
                intervals.append((group[0].date_from, group[-1].date_to))
        elif allocation_type == 'semi':
            half = len(periods) // 2
            first = periods[:half]
            second = periods[half:]
            if first:
                intervals.append((first[0].date_from, first[-1].date_to))
            if second:
                intervals.append((second[0].date_from, second[-1].date_to))
        else:
            intervals.append((fiscal.date_from, fiscal.date_to))
        return intervals

    def action_allocate(self):
        self.ensure_one()
        budget = self
        fiscal = budget.fiscal_year_id
        if not fiscal:
            raise UserError(_('Please set a Fiscal Year on the parent Budget before creating allocations.'))
        company = budget.company_id or self.env.company
        allocation_type = company.budget_allocation_type or 'month'
        intervals = self._intervals_from_fiscal(fiscal, allocation_type)
        if not intervals:
            raise UserError(_('No intervals were generated for the fiscal year.'))
        BudgetLine = self.env['budget.lines']
        existing_lines = BudgetLine.search([('budget_id', '=', budget.id)])
        if existing_lines:
            existing_lines.unlink()
        # iterate through distributions and create lines as required
        for prep_line in budget.budget_distribution_ids:
            approved_amount = prep_line.approved_amount or 0.0
            interval_count = len(intervals) if intervals else 1
            split_amount = approved_amount / interval_count if interval_count else approved_amount
            vals_list = []
            for idx, (date_from, date_to) in enumerate(intervals):
                vals_list.append({
                    'budget_id': budget.id,
                    'account_chapter_id': prep_line.account_chapter_id.id,
                    'account_sub_chapter_id': prep_line.account_sub_chapter_id.id,
                    'account_id': prep_line.account_id.id,
                    'segment1': prep_line.segment1.id,
                    'segment2': prep_line.segment2.id,
                    'segment3': prep_line.segment3.id,
                    'segment4': prep_line.segment4.id,
                    'segment5': prep_line.segment5.id,
                    'segment6': prep_line.segment6.id,
                    'segment7': prep_line.segment7.id,
                    'analytic_account_id': prep_line.analytic_account_id.id,
                    'approved_amount': prep_line.approved_amount,
                    'date_from': date_from,
                    'date_to': date_to,
                    'currency_id': company.currency_id.id,
                    'distribution_line_id': prep_line.pbs_budget_line,
                    'planned_amount': split_amount,
                    'practical_amount': 0.0,
                    'budget_distribution_id': prep_line.id,
                })
            if vals_list:
                BudgetLine.create(vals_list)
        return True
    
    
    
    def _intervals_from_fiscal(self, fiscal, allocation_type):
        """
        Return list of (date_from, date_to) tuples based on fiscal year periods.
        """
        periods = fiscal.period_ids
        if not periods:
            return []

        intervals = []

        if allocation_type == 'month':
            # one allocation per fiscal period
            for p in periods:
                intervals.append((p.date_from, p.date_to))
                print("----------------------------intervals",intervals)

        elif allocation_type == 'quarter':
            # group every 3 periods
            for i in range(0, len(periods), 3):
                group = periods[i:i+3]
                intervals.append((group[0].date_from, group[-1].date_to))

        elif allocation_type == 'semi':
            # first half and second half
            half = len(periods) // 2
            first = periods[:half]
            second = periods[half:]
            if first:
                intervals.append((first[0].date_from, first[-1].date_to))
            if second:
                intervals.append((second[0].date_from, second[-1].date_to))

        else:
            intervals.append((fiscal.date_from, fiscal.date_to))

        return intervals
    
    
    
    
    @api.onchange("fiscal_year_id")
    def _onchange_fiscal_year_id(self):
        if self.fiscal_year_id:
            self.date_from = self.fiscal_year_id.date_from
            self.date_to = self.fiscal_year_id.date_to

    @api.constrains("date_from", "date_to", "fiscal_year_id")
    def _check_budget_dates_in_fiscal_year(self):
        for rec in self:
            if rec.fiscal_year_id:
                fy = rec.fiscal_year_id
                if rec.date_from < fy.date_from or rec.date_to > fy.date_to:
                    raise ValidationError(
                        "The budget period must be within the selected fiscal year periods (%s - %s)." 
                        % (fy.date_from, fy.date_to)
                    )
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("----------------------------get_views_budget")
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
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue
            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("column_invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['column_invisible'] = True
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
        
        tree_meta = res['views'].get('list')
        if tree_meta and tree_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(tree_meta['arch'].encode('utf-8'))
            except Exception:
                return res

            company = self.env.company

            for btn in tree_arch.xpath("//header/button"):
                btn_name = btn.get("name")

                if btn_name == "action_payment_validate_tier":
                    if company.mass_validate_label:
                        btn.set("string", company.mass_validate_label)

                elif btn_name == "action_payment_reject_tier":
                    if company.mass_reject_label:
                        btn.set("string", company.mass_reject_label)

            tree_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')

        return res
    
    
    @api.constrains('fiscal_year_id', 'date_from', 'date_to')
    def _check_date_range_overlap(self):
        for record in self:
            if not record.fiscal_year_id or not record.date_from or not record.date_to:
                continue


            overlapping = self.search([
                ('id', '!=', record.id),
                ('fiscal_year_id', '=', record.fiscal_year_id.id),

                ('date_from', '<=', record.date_to),
                ('date_to', '>=', record.date_from),
            ], limit=1)

            if overlapping:
                raise ValidationError(_(
                    "You cannot create overlapping budgets for the same Fiscal Year.\n"
                    "Another budget already exists in this period."
                ))

