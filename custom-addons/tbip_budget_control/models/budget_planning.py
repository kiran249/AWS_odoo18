from odoo import api, fields, models, _
import json
from odoo.exceptions import ValidationError, UserError
from lxml import etree
from datetime import datetime,date
from collections import defaultdict
from odoo.tools.float_utils import float_compare
from dateutil.relativedelta import relativedelta
# from gevent.libev.corecext import child


# Budget categories that use the segment-detail breakdown workflow.
# These categories share the same UI/data behaviour:
#   - amt_minus_2 / amt_minus_1 columns hidden on the planning_line_ids list
#   - "> Details" button on each planning line
#   - One2many to budget.planning.line.detail with segment-level rows
#   - amt_minus_2 / amt_minus_1 fetched via the "Fetch Previous Year Amounts"
#     button on the Details form
#   - _compute_totals classifies only income/expense (no debt)
DETAIL_BASED_CATEGORIES = ('extra_budgetary_funds', 'technical_budget')


class BudgetPlanning(models.Model):
    _name = "budget.planning"
    _description = "Budget Planning"
    _inherit = ["mail.thread","auth.document.mixin","statusbar.time.mixin"]

    name = fields.Char(string="Planning Name")
    fiscal_year_id = fields.Many2one('account.fiscal.year', string="Budget Year", required=True)
    planning_line_ids = fields.One2many('budget.planning.line', 'planning_id', string='Planning Lines')
    previous_planning_id = fields.Many2one('budget.planning', compute="_compute_previous_planning", store=True)

    gdp_growth_rate = fields.Float(store=True)
    gdp_growth_rate_1 = fields.Float(store=True)
    gdp_growth_rate_2 = fields.Float(store=True)
    
    annual_inflation = fields.Monetary(store=True)
    annual_inflation_1 = fields.Monetary(store=True)
    annual_inflation_2 = fields.Monetary(store=True)
    
    debt_to_gdp_ratio = fields.Float(store=True)
    debt_to_gdp_ratio_1 = fields.Float(store=True)
    debt_to_gdp_ratio_2 = fields.Float(store=True)
    
    exchange_rate = fields.Float(store=True)
    exchange_rate_1 = fields.Float(store=True)
    exchange_rate_2 = fields.Float(store=True)

    gdp_label = fields.Char(compute="_compute_macro_labels", help="{GDP Growth Rate} = {Expected percentage growth of the economy}")
    gdp_label_1 = fields.Char(compute="_compute_macro_labels", help="{GDP Growth Rate} = {Expected percentage growth of the economy}")
    gdp_label_2 = fields.Char(compute="_compute_macro_labels", help="{GDP Growth Rate} = {Expected percentage growth of the economy}")
    
    inflation_label = fields.Char(compute="_compute_macro_labels", help="{Annual Inflation} = {Expected increase in prices over the year}")
    inflation_label_1 = fields.Char(compute="_compute_macro_labels", help="{Annual Inflation} = {Expected increase in prices over the year}")
    inflation_label_2 = fields.Char(compute="_compute_macro_labels", help="{Annual Inflation} = {Expected increase in prices over the year}")
    
    debt_to_label = fields.Char(compute="_compute_macro_labels", help="{Debt to GDP Ratio} = {Total Debt} ÷ {GDP}")
    debt_label_1 = fields.Char(compute="_compute_macro_labels", help="{Debt to GDP Ratio} = {Total Debt} ÷ {GDP}")
    debt_label_2 = fields.Char(compute="_compute_macro_labels", help="{Debt to GDP Ratio} = {Total Debt} ÷ {GDP}")
    
    exchange_label = fields.Char(compute="_compute_macro_labels", help="{Exchange Rate} = {Value of currency compared to foreign currency}")
    exchange_label_1 = fields.Char(compute="_compute_macro_labels", help="{Exchange Rate} = {Value of currency compared to foreign currency}")
    exchange_label_2 = fields.Char(compute="_compute_macro_labels", help="{Exchange Rate} = {Value of currency compared to foreign currency}")
    
    deficit_threshold = fields.Monetary(store=True)
    deficit_threshold_1 = fields.Monetary(store=True)
    deficit_threshold_2 = fields.Monetary(store=True)
    
    deficit_label = fields.Char(compute="_compute_macro_labels", help="{Deficit Threshold} = {Maximum allowed gap between Expenditure and Receipts}")
    deficit_label_1 = fields.Char(compute="_compute_macro_labels", help="{Deficit Threshold} = {Maximum allowed gap between Expenditure and Receipts}")
    deficit_label_2 = fields.Char(compute="_compute_macro_labels", help="{Deficit Threshold} = {Maximum allowed gap between Expenditure and Receipts}")

    debt_limit = fields.Monetary(store=True)
    debt_limit_1 = fields.Monetary(store=True)
    debt_limit_2 = fields.Monetary(store=True)
    
    debt_limit_label = fields.Char(compute="_compute_macro_labels", help="{Debt Limit} = {Maximum borrowing allowed for the year}")
    debt_limit_label_1 = fields.Char(compute="_compute_macro_labels", help="{Debt Limit} = {Maximum borrowing allowed for the year}")
    debt_limit_label_2 = fields.Char(compute="_compute_macro_labels", help="{Debt Limit} = {Maximum borrowing allowed for the year}")
    
    contingency_provision = fields.Float(string="Contingency Provision (%)")
    contingency_provision_1 = fields.Float(string="Contingency Provision FY+1 (%)")
    contingency_provision_2 = fields.Float(string="Contingency Provision FY+2 (%)")
    
    contingency_label = fields.Char(compute="_compute_macro_labels", help="{Contingency Provision (%)} = {Percentage of funds reserved for unexpected expenses}")
    contingency_label_1 = fields.Char(compute="_compute_macro_labels", help="{Contingency Provision (%)} = {Percentage of funds reserved for unexpected expenses}")
    contingency_label_2 = fields.Char(compute="_compute_macro_labels", help="{Contingency Provision (%)} = {Percentage of funds reserved for unexpected expenses}")

    company_id = fields.Many2one('res.company', string='Company', store=True, readonly=True,default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', store=True, readonly=True)

    income = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    income_fy_plus_1=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    income_fy_plus_2=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    
    expense = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    expense_fy_plus_1=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    expense_fy_plus_2=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    
    debt = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    debt_fy_plus_1=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    debt_fy_plus_2=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    
    balance = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    balance_fy_plus_1 = fields.Monetary(currency_field='currency_id',compute='_compute_totals',store=True)
    balance_fy_plus_2 = fields.Monetary(currency_field='currency_id',compute='_compute_totals',store=True)

    income_label = fields.Char(compute="_compute_total_labels", help="{Projected Receipts} = {Total of all income-type accounts}")
    income_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Projected Receipts} = {Total of all income-type accounts}")
    income_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Projected Receipts} = {Total of all income-type accounts}")
    
    #Expenditure 
    expense_label = fields.Char(compute="_compute_total_labels", help="{Expenditure} = {Total of all expense accounts} + {Debt Payments}")
    expense_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Expenditure} = {Total of all expense accounts} + {Debt Payments}")
    expense_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Expenditure} = {Total of all expense accounts} + {Debt Payments}")
    
    debt_label = fields.Char(compute="_compute_total_labels", help="{Debt Receipt Total} = {Total of all debt receipt accounts}")
    debt_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Debt Receipt Total} = {Total of all debt receipt accounts}")
    debt_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Debt Receipt Total} = {Total of all debt receipt accounts}")
    
    balance_label = fields.Char(compute="_compute_total_labels", help="{Balance} = {Projected Receipts} - {Expenditure}")
    balance_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Balance} = {Projected Receipts} - {Expenditure}")
    balance_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Balance} = {Projected Receipts} - {Expenditure}")

    budget_content = fields.Html(string='Budget Planning Content', sanitize=False, translate=True)
    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    resource_envelope_content = fields.Char(string="Resource Envelope Content")
    contingency_provision = fields.Monetary(currency_field='currency_id', string='Contingency Provision')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('approved', 'Approved'),        
        ],default='draft',string="Status")
    
    active=fields.Boolean(string="Active",default=True)
    budget_category = fields.Selection(
        selection=[
            ('general_budget', 'Resource Envelope'),
            ('extra_budgetary_funds', 'Extra Budgetary Funds'),
            ('technical_budget', 'Technical Budget'),
        ],
        string="Budget Category",
        default='general_budget',
        required=True,
        store=True,
        tracking=True,
    )
    macro_indicator_line_ids = fields.One2many(
        'budget.planning.macro.line',
        'planning_id',
        string="Macro Indicators"
    )

    re_move_id = fields.Many2one(
        'account.move', string='Resource Envelope Journal Entry',
        readonly=True, copy=False,
    )

    #Dept Payment

    debt_payment = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    debt_payment_fy_plus_1=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    debt_payment_fy_plus_2=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    debt_payment_label = fields.Char(compute="_compute_total_labels", help="{Debt Payment Total} = {Total of all debt repayment amounts}")
    debt_payment_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Debt Payment Total} = {Total of all debt repayment amounts}")
    debt_payment_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Debt Payment Total} = {Total of all debt repayment amounts}")

    #Net
    net = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    net_fy_plus_1=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    net_fy_plus_2=fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    net_label = fields.Char(compute="_compute_total_labels", help="{Net} = {Debt Receipts} - {Balance}")
    net_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Net} = {Debt Receipts} - {Balance}")
    net_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Net} = {Debt Receipts} - {Balance}")

    #Gross RE
    gross_re = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    gross_re_fy_plus_1 = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    gross_re_fy_plus_2 = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    gross_re_label = fields.Char(compute="_compute_total_labels", help="{Gross Resource Envelope} = {Projected Receipts} + {Debt Receipts}")
    gross_re_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Gross Resource Envelope} = {Projected Receipts} + {Debt Receipts}")
    gross_re_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Gross Resource Envelope} = {Projected Receipts} + {Debt Receipts}")

    # Contingency Amount
    contingency_amount = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    contingency_amount_fy_plus_1 = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    contingency_amount_fy_plus_2 = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    contingency_amount_label = fields.Char(compute="_compute_total_labels", help="{Contingency Amount} = ({Gross Resource Envelope} - {Debt Payments}) × Contingency %")
    contingency_amount_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Contingency Amount} = ({Gross Resource Envelope} - {Debt Payments}) × Contingency %")
    contingency_amount_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Contingency Amount} = ({Gross Resource Envelope} - {Debt Payments}) × Contingency %")

    #Net RE
    net_re = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    net_re_fy_plus_1 = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    net_re_fy_plus_2 = fields.Monetary(currency_field='currency_id', compute='_compute_totals', store=True)
    net_re_label = fields.Char(compute="_compute_total_labels", help="{Net Resource Envelope} = {Gross Resource Envelope} - {Debt Payments} - {Contingency Amount}")
    net_re_label_fy1 = fields.Char(compute="_compute_total_labels", help="{Net Resource Envelope} = {Gross Resource Envelope} - {Debt Payments} - {Contingency Amount}")
    net_re_label_fy2 = fields.Char(compute="_compute_total_labels", help="{Net Resource Envelope} = {Gross Resource Envelope} - {Debt Payments} - {Contingency Amount}")

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    budget_plan_count = fields.Integer(compute='_compute_budget_plan_count', string='Budget Plans')

    # is_dmfas = fields.Boolean(
    #     string='DMFAS Import',
    #     default=lambda self: self.env.context.get('default_is_dmfas', False),
    # )

    segment1_domain = fields.Char(compute='_compute_segment1_domain')

    def _get_re_config_line(self):
        self.ensure_one()
        return self.env['budget.account.config'].sudo()._get_config_line(
            self.fiscal_year_id, 'general_budget_fund', self.company_id)

    def _get_re_je_amount(self):
        self.ensure_one()
        return self.net_re

    def _validate_re_je_config(self):
        for rec in self:
            if rec.budget_category != 'general_budget':
                continue
            line = rec._get_re_config_line()
            if line and not line.post_entry:
                continue
            if not line:
                raise ValidationError(_(
                    "No 'General Budget Fund' account configuration found for "
                    "budget year '%s'. Configure it under Budget > Configuration "
                    "> Budget Account Configuration before approving."
                ) % (rec.fiscal_year_id.display_name or ''))
            missing = []
            if not line.journal_id:
                missing.append(_("Journal"))
            if not line.debit_account_id:
                missing.append(_("Debit Account"))
            if not line.credit_account_id:
                missing.append(_("Credit Account"))
            if missing:
                raise ValidationError(_(
                    "Resource Envelope journal configuration is incomplete for "
                    "budget year '%(fy)s'. Missing: %(fields)s."
                ) % {'fy': rec.fiscal_year_id.display_name or '',
                     'fields': ", ".join(missing)})

    def _create_re_journal_entry(self):
        Move = self.env['account.move'].sudo()
        for rec in self:
            if rec.budget_category != 'general_budget':
                continue
            if rec.re_move_id:
                continue
            line = rec._get_re_config_line()
            if not line or not line.post_entry:
                continue
            amount = rec._get_re_je_amount()
            if not amount:
                continue
            label = _("Resource Envelope %s") % (rec.name or rec.display_name or '')
            move = Move.create({
                'move_type': 'entry',
                'journal_id': line.journal_id.id,
                'date': fields.Date.context_today(rec),
                'ref': label,
                'segment1': line.segment1.id or False,
                'segment2': line.segment2.id or False,
                'line_ids': [
                    (0, 0, {'name': label, 'account_id': line.debit_account_id.id,
                            'debit': amount, 'credit': 0.0}),
                    (0, 0, {'name': label, 'account_id': line.credit_account_id.id,
                            'debit': 0.0, 'credit': amount}),
                ],
            })
            move.action_post()
            rec.re_move_id = move.id
        return True

    
    @api.constrains('fiscal_year_id', 'budget_category')
    def _check_budget_circular_approved(self):
        for rec in self:
            if rec.budget_category in ('technical_budget', 'extra_budgetary_funds'):
                self.env['budget.circular']._check_circular_approved(rec.fiscal_year_id, 'recurrent')
    
    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_circular_check(self):
        try:
            self._check_budget_circular_approved()
        except ValidationError as e:
            return {'warning': {'title': _("Budget Circular"), 'message': e.args[0]}}
    
    @api.depends('budget_category')
    def _compute_segment1_domain(self):
        allowed = self.env.user.allowed_segment1_ids.ids
        for rec in self:
            domain = [('block_entries', '=', False)]
            if allowed:
                domain.append(('id', 'child_of', allowed))
            if rec.budget_category == 'technical_budget':
                domain.append(('include_in_technical_revenue_budget', '=', True))
            rec.segment1_domain = json.dumps(domain)
    
    
    def _compute_budget_plan_count(self):
        for rec in self:
            rec.budget_plan_count = self.env['budget.plan'].search_count([
                ('from_fiscal_year_id', '=', rec.fiscal_year_id.id)
            ]) if rec.fiscal_year_id else 0

    
    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.planning'

    
    
    
    def _get_technical_receipts_error(self):
        """Return an error message if expenditure exceeds projected receipts
        in any of the three years for EBF or Technical Budget, else False."""
        self.ensure_one()
        if self.budget_category not in ('technical_budget', 'extra_budgetary_funds'):
            return False
        category_label = dict(self._fields['budget_category']._description_selection(self.env)).get(self.budget_category)
        year = self.fiscal_year_id.date_from.year if self.fiscal_year_id.date_from else False
        rounding = self.currency_id.rounding or 0.01
        checks = [
            (self.income, self.expense, year),
            (self.income_fy_plus_1, self.expense_fy_plus_1, year + 1 if year else False),
            (self.income_fy_plus_2, self.expense_fy_plus_2, year + 2 if year else False),
        ]
        for receipts, expenditure, label in checks:
            if float_compare(expenditure or 0.0, receipts or 0.0, precision_rounding=rounding) > 0:
                return _(
                    "%(category)s %(year)s: Expenditure (%(exp)s) cannot be "
                    "greater than Projected Receipts (%(inc)s).",
                    category=category_label,
                    year=label or _("FY"),
                    exp=f"{expenditure:,.2f}",
                    inc=f"{receipts:,.2f}",
                )
        return False

    # @api.onchange('planning_line_ids')
    # def _onchange_technical_receipts_check(self):
    #     msg = self._get_technical_receipts_error()
    #     if msg:
    #         raise ValidationError(msg)
    
    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') in ('pending_approval', 'approved'):
            for rec in self:
                msg = rec._get_technical_receipts_error()
                if msg:
                    raise ValidationError(msg)
        if vals.get('state') == 'approved':
            self._validate_re_je_config()      # raises if not configured
            self._create_re_journal_entry()    # posts the JE (skipped if post disabled)
        return res
    
    
    def action_copy_from_previous_budget(self):
        self.ensure_one()
    
        if not self.fiscal_year_id:
            raise UserError("Please select Fiscal Year first.")
    
        return {
            'type': 'ir.actions.act_window',
            'name': 'Select Previous Budget',
            'res_model': 'budget.copy.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_current_budget_id': self.id,
                'default_fiscal_year_id': self.fiscal_year_id.id,
            }
        }
        
        
    # @api.depends(
    #     'planning_line_ids.amt_current',
    #     'planning_line_ids.account_id',
    #     'planning_line_ids.account_chapter_id',
    #     'planning_line_ids.account_sub_chapter_id'
    # )
    # def _compute_totals(self):
    #     for rec in self:
    #         income = 0.0
    #         expense = 0.0
    #         debt = 0.0
    #
    #         all_lines = rec.planning_line_ids
    #         root_lines = all_lines.filtered(lambda l: not l.parent_line_id)
    #
    #         def get_leaves(parent):
    #             """Recursively find leaf lines under a given parent."""
    #             children = all_lines.filtered(lambda l, p=parent: l.parent_line_id.id == p.id)
    #             if not children:
    #                 return parent
    #             result = self.env['budget.planning.line']
    #             for child in children:
    #                 result |= get_leaves(child)
    #             return result
    #
    #         def classify(chapter_type, amount):
    #             nonlocal income, expense, debt
    #             if chapter_type in ('income', 'debt_receipt'):
    #                 income += amount
    #             elif chapter_type in ('expense', 'debt_payment'):
    #                 expense += amount
    #             if chapter_type == 'debt_receipt':
    #                 debt += amount
    #
    #         for line in root_lines:
    #             leaves = get_leaves(line)
    #
    #             if leaves.ids != [line.id]:
    #                 for leaf in leaves:
    #                     classify(leaf.account_sub_chapter_id.chapter_type, leaf.amt_current)
    #             else:
    #                 classify(line.account_sub_chapter_id.chapter_type, line.amt_current)
    #
    #         rec.income = income
    #         rec.expense = expense
    #         rec.debt = debt
    #         rec.balance = income - expense
    
    @api.depends(
    'budget_category',
    'contingency_provision','contingency_provision_1',
    'contingency_provision_2',
    'planning_line_ids.amt_current',
    'planning_line_ids.amt_plus_1',
    'planning_line_ids.amt_plus_2',
    'planning_line_ids.account_id',
    'planning_line_ids.account_chapter_id',
    'planning_line_ids.account_sub_chapter_id'
    )
    def _compute_totals(self):
        for rec in self:
    
            all_lines = rec.planning_line_ids
            root_lines = all_lines.filtered(lambda l: not l.parent_line_id)
            is_general = rec.budget_category == 'general_budget'
            # is_extra_budgetary = rec.budget_category == 'extra_budgetary_funds'
    
            def get_leaves(parent):
                children = all_lines.filtered(lambda l, p=parent: l.parent_line_id.id == p.id)
                if not children:
                    return parent
                result = self.env['budget.planning.line']
                for child in children:
                    result |= get_leaves(child)
                return result
    
            
            def compute_amount(field_name):
                
                income = 0.0
                expense = 0.0
                debt = 0.0
                debt_payment = 0.0
    
                def classify(chapter_type, amount):
                    nonlocal income, expense, debt, debt_payment
                    #amount = abs(amount)  
    
                    # For Extra Budgetary Funds, only income/expense chapter
                    # types are considered. Debt receipt / debt payment lines
                    # are ignored from the totals because debt is not part of
                    # the EBF resource envelope.
                    # if is_extra_budgetary:
                    #     if chapter_type == 'income':
                    #         income += amount
                    #     elif chapter_type == 'expense':
                    #         expense += amount
                    #     return

                    if chapter_type == 'income':
                        income += amount
                    elif chapter_type == 'expense':
                        expense += amount
                    elif chapter_type == 'debt_payment':
                        debt_payment += amount
                        expense += amount
                    elif chapter_type == 'debt_receipt':
                        debt += amount
    
                for line in root_lines:
                    leaves = get_leaves(line)
    
                    if leaves.ids != [line.id]:
                        for leaf in leaves:
                            amount = getattr(leaf, field_name, 0.0)
                            classify(leaf.account_sub_chapter_id.chapter_type, amount)
                    else:
                        amount = getattr(line, field_name, 0.0)
                        classify(line.account_sub_chapter_id.chapter_type, amount)
    
                return income, expense, debt, debt_payment
    
            # ================= FY Current =================
            income, expense, debt, debt_payment = compute_amount('amt_current')
    
            rec.income = abs(income)
            rec.expense = abs(expense)
            rec.balance = abs(income) - abs(expense)

            if is_general:
                rec.debt = abs(debt)
                rec.debt_payment = abs(debt_payment)
                rec.net = abs(rec.debt - rec.balance)
                rec.gross_re = abs(income + debt)
                rec.contingency_amount = abs(
                    (rec.gross_re - rec.debt_payment) * rec.contingency_provision
                )
                rec.net_re = abs(
                    rec.gross_re - debt_payment - rec.contingency_amount
                )
            else:
                rec.debt = 0.0
                rec.debt_payment = 0.0
                rec.net = 0.0
                rec.gross_re = 0.0
                rec.contingency_amount = 0.0
                rec.net_re = 0.0
    
            #FY +1
            income1, expense1, debt1, debt_payment1 = compute_amount('amt_plus_1')
    
            # rec.income_fy_plus_1 = income1
            rec.income_fy_plus_1 = abs(income1)

            rec.expense_fy_plus_1 = abs(expense1)
            rec.balance_fy_plus_1 = abs(income1) - abs(expense1)

            if is_general:
                rec.debt_fy_plus_1 = abs(debt1)
                rec.debt_payment_fy_plus_1 = abs(debt_payment1)
                rec.net_fy_plus_1 = abs(rec.debt_fy_plus_1 - rec.balance_fy_plus_1)
                rec.gross_re_fy_plus_1 = abs(income1 + debt1)
                rec.contingency_amount_fy_plus_1 = abs(
                    (rec.gross_re_fy_plus_1 - rec.debt_payment_fy_plus_1) * rec.contingency_provision_1
                )
                rec.net_re_fy_plus_1 = abs(
                    rec.gross_re_fy_plus_1 - debt_payment1 - rec.contingency_amount_fy_plus_1
                )
            else:
                rec.debt_fy_plus_1 = 0.0
                rec.debt_payment_fy_plus_1 = 0.0
                rec.net_fy_plus_1 = 0.0
                rec.gross_re_fy_plus_1 = 0.0
                rec.contingency_amount_fy_plus_1 = 0.0
                rec.net_re_fy_plus_1 = 0.0
    
            # FY+2
            income2, expense2, debt2, debt_payment2 = compute_amount('amt_plus_2')
    
            # rec.income_fy_plus_2 = income2
            rec.income_fy_plus_2 = abs(income2)
            rec.expense_fy_plus_2 = abs(expense2)
            rec.balance_fy_plus_2 = abs(income2) - abs(expense2)

            if is_general:
                rec.debt_fy_plus_2 = abs(debt2)
                rec.debt_payment_fy_plus_2 = abs(debt_payment2)
                rec.net_fy_plus_2 = abs(rec.debt_fy_plus_2 - rec.balance_fy_plus_2)
                rec.gross_re_fy_plus_2 = abs(income2 + debt2)
                rec.contingency_amount_fy_plus_2 = abs(
                    (rec.gross_re_fy_plus_2 - rec.debt_payment_fy_plus_2) * rec.contingency_provision_2
                )
                rec.net_re_fy_plus_2 = abs(
                    rec.gross_re_fy_plus_2 - debt_payment2 - rec.contingency_amount_fy_plus_2
                )
            else:
                rec.debt_fy_plus_2 = 0.0
                rec.debt_payment_fy_plus_2 = 0.0
                rec.net_fy_plus_2 = 0.0
                rec.gross_re_fy_plus_2 = 0.0
                rec.contingency_amount_fy_plus_2 = 0.0
                rec.net_re_fy_plus_2 = 0.0
            
            
    @api.depends('fiscal_year_id')
    def _compute_total_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
    
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year
    
            # Revenue Labels
            rec.income_label = f"{year}" if year else "FY"
            rec.income_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.income_label_fy2 = f"{year + 2}" if year else "FY+2"
    
            #  Expense Labels
            rec.expense_label = f"{year}" if year else "FY"
            rec.expense_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.expense_label_fy2 = f"{year + 2}" if year else "FY+2"
            
    
            #  Debt Labels
            rec.debt_label = f"{year}" if year else "FY"
            rec.debt_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.debt_label_fy2 = f"{year + 2}" if year else "FY+2"
            
            #Balance Label
            rec.balance_label = f"{year}" if year else "FY"
            rec.balance_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.balance_label_fy2 = f"{year + 2}" if year else "FY+2"

            #Debt Payment Labels
            rec.debt_payment_label = f"{year}" if year else "FY"
            rec.debt_payment_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.debt_payment_label_fy2 = f"{year + 2}" if year else "FY+2"

            # Net Resource Labels
            rec.net_re_label = f"{year}" if year else "FY"
            rec.net_re_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.net_re_label_fy2 = f"{year + 2}" if year else "FY+2"

            # Gross Resource Labels
            rec.gross_re_label = f"{year}" if year else "FY"
            rec.gross_re_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.gross_re_label_fy2 = f"{year + 2}" if year else "FY+2"

            # Contingency Labels
            rec.contingency_amount_label = f"{year}" if year else "FY"
            rec.contingency_amount_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.contingency_amount_label_fy2 = f"{year + 2}" if year else "FY+2"

            # Net Label
            rec.net_label = f"{year}" if year else "FY"
            rec.net_label_fy1 = f"{year + 1}" if year else "FY+1"
            rec.net_label_fy2 = f"{year + 2}" if year else "FY+2"

    @api.depends('fiscal_year_id')
    def _compute_macro_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
    
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year
    
            # ---------------- GDP ----------------
            rec.gdp_label = f"{year} " if year else " FY"
            rec.gdp_label_1 = f"{year + 1} " if year else " FY+1"
            rec.gdp_label_2 = f"{year + 2} " if year else " FY+2"
    
            # ---------------- Inflation ----------------
            rec.inflation_label = f"{year} " if year else "FY"
            rec.inflation_label_1 = f"{year + 1} " if year else " FY+1"
            rec.inflation_label_2 = f"{year + 2} " if year else " FY+2"
    
            # ---------------- Debt ----------------
            rec.debt_to_label = f"{year} " if year else " FY"
            rec.debt_label_1 = f"{year + 1} " if year else " FY+1"
            rec.debt_label_2 = f"{year + 2} " if year else " FY+2"
    
            # ---------------- Exchange ----------------
            rec.exchange_label = f"{year} " if year else " FY"
            rec.exchange_label_1 = f"{year + 1} " if year else " FY+1"
            rec.exchange_label_2 = f"{year + 2} " if year else " FY+2"
            # ---------------- Deficit ----------------
            rec.deficit_label = f"{year}" if year else "FY"
            rec.deficit_label_1 = f"{year + 1}" if year else "FY+1"
            rec.deficit_label_2 = f"{year + 2}" if year else "FY+2"
            
            # ---------------- Debt Limit ----------------
            rec.debt_limit_label = f"{year}" if year else "FY"
            rec.debt_limit_label_1 = f"{year + 1}" if year else "FY+1"
            rec.debt_limit_label_2 = f"{year + 2}" if year else "FY+2"
            
            # ---------------- Contingency ----------------
            rec.contingency_label = f"{year}" if year else "FY"
            rec.contingency_label_1 = f"{year + 1}" if year else "FY+1"
            rec.contingency_label_2 = f"{year + 2}" if year else "FY+2"
            
            

    # @api.depends('planning_line_ids.account_chapter_id')
    # def _compute_labels(self):
    #     for rec in self:
    #         rec.income_label = "Revenue Total"
    #         rec.expense_label = "Expense Total"
    #         rec.debt_label = "Debt Receipt Total"
    #         rec.balance_label = "Balance"

    @api.depends('fiscal_year_id', 'budget_category')
    def _compute_previous_planning(self):
        for rec in self:
            rec.previous_planning_id = False

            if not rec.fiscal_year_id or not rec.budget_category:
                continue

            prev_year = self.env['account.fiscal.year'].search([
                ('date_to', '<', rec.fiscal_year_id.date_from)
            ], order='date_to desc', limit=1)

            if not prev_year:
                continue

            prev_planning = self.search([
                ('fiscal_year_id', '=', prev_year.id),
                ('budget_category', '=', rec.budget_category),
                ('state', '=', 'approved'),
            ], limit=1)

            if prev_planning:
                rec.previous_planning_id = prev_planning

    
    def action_view_budget_plans(self):
        self.ensure_one()
        plans = self.env['budget.plan'].search([('from_fiscal_year_id', '=', self.fiscal_year_id.id)])
        action = self.env['ir.actions.act_window']._for_xml_id('tbip_budget_plan.action_budget_plan')
        action['view_mode'] = 'list,form'
        action['views'] = [(False, 'list'), (False, 'form')]
        action['domain'] = [('id', 'in', plans.ids)]
        return action
    
    def action_view_previous_planning(self):
        self.ensure_one()

        if not self.previous_planning_id:
            return

        return {
            'type': 'ir.actions.act_window',
            'name': 'Previous Budget Planning',
            'res_model': 'budget.planning',
            'view_mode': 'form',
            'res_id': self.previous_planning_id.id,
            'target': 'current',
        }

    CATEGORY_SEQUENCE_MAP = {
        'general_budget': 'tbip.budget.planning',
        'extra_budgetary_funds': 'tbip.budget.planning.extra',
        'technical_budget': 'tbip.budget.planning.technical',
    }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '') == '':
                category = vals.get('budget_category') or self.env.context.get('default_budget_category', 'general_budget')
                seq_code = self.CATEGORY_SEQUENCE_MAP.get(category, 'tbip.budget.planning')
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or 'New'
        return super().create(vals_list)

    @api.constrains('fiscal_year_id', 'budget_category')
    def _check_unique_fiscal_year(self):
        for rec in self:
            existing = self.search([
                ('id', '!=', rec.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('budget_category', '=', rec.budget_category),
            ], limit=1)

            if existing:
                raise ValidationError(
                    "Budget Planning already exists for this Fiscal Year and category."
                )




    def action_fetch_from_budget(self):
        Budget = self.env['budget.budget']
    
        for rec in self:
            if not rec.fiscal_year_id:
                raise ValidationError("Please select a Fiscal Year.")

            # Skip prior-year approved amount fetch for detail-based categories:
            # FY-1 (amt_minus_1) is hidden and unused for those categories.
            if rec.budget_category in DETAIL_BASED_CATEGORIES:
                continue

            target_year = rec.fiscal_year_id.date_to.year - 1
    
            prev_year = self.env['account.fiscal.year'].sudo().search([
                ('date_to', '>=', date(target_year, 1, 1)),
                ('date_to', '<=', date(target_year, 12, 31)),
            ], limit=1)
    
            if not prev_year:
                continue
    
            budgets = Budget.search([
                ('fiscal_year_id', '=', prev_year.id),
            ])
    
            if not budgets:
                continue
    
            dist_lines = budgets.mapped('budget_distribution_ids')
            budget_types = self.env['budget.type'].search([])
    
            for line in rec.planning_line_ids:
    
                if not line.account_id:
                    line.amt_minus_1 = 0.0
                    continue
    
                total_approved = 0.0
    
                for btype in budget_types:
                      
                    allowed_groups = btype.account_chapter_ids.ids
    
                    if line.account_id.account_chapter_id.id not in allowed_groups:
                        continue
                      
                    child_accounts = self.env['account.account'].with_context(
                        show_parent_account=True
                    ).sudo().search([
                        ('id', 'child_of', line.account_id.id),
                        ('account_type', '!=', 'view'),
                    ])
    
                    if not child_accounts:
                        child_accounts = line.account_id
                        
    
                    
                    matched_lines = dist_lines.filtered(lambda d:
                        d.account_id.id in child_accounts.ids
                        and d.account_id.account_chapter_id.id in allowed_groups
                    )
    
                    if not matched_lines:
                        continue
                     
                    def has_matching_segment(d, _btype=btype):
                        for i in range(1, 11):
                            segment = getattr(d, f'segment{i}', False)
                            if segment and segment.plan_id.id == _btype.segment_id.id:
                                return True
                        return False
    
                    if btype.segment_id and btype.segment_control == 'set':
                        matched_lines = matched_lines.filtered(has_matching_segment)
                        
    
                    elif btype.segment_id and btype.segment_control == 'not_set':
                        matched_lines = matched_lines.filtered(
                            lambda d: not has_matching_segment(d)
                        )
    
                    if not matched_lines:
                        continue
    
                    total_approved = sum(matched_lines.mapped('approved_amount'))
                    break   
                line.amt_minus_1 = total_approved





    # def action_load_accounts(self):
    #     for record in self:

    #         target_year = record.fiscal_year_id.date_from.year - 2
    #         fiscal_year_minus_2 = self.env['account.fiscal.year'].sudo().search([
    #             ('date_to', '>=', date(target_year, 1, 1)),
    #             ('date_to', '<=', date(target_year, 12, 31)),
    #         ], limit=1)


    #         date_from = fiscal_year_minus_2.date_from
    #         date_to = fiscal_year_minus_2.date_to

    #         parent_accounts = self.env['account.account'].with_context(
    #             show_parent_account=True
    #         ).sudo().search([
    #             ('child_ids', '!=', False),
    #             ('parent_id', '=', False),
    #             ('show_in_re', '=', True)
    #         ])


    #         parent_accounts = parent_accounts.sorted(
    #             key=lambda acc: acc.chapter_group_id.sequence or 0
    #         )

    #         lines = []
    #         seq = 1

    #         for acc in parent_accounts:
    #             all_accounts = self.env['account.account'].with_context(
    #                 date_from=date_from,
    #                 date_to=date_to,
    #                 state='posted',
    #                 strict_range=True,
    #                 show_parent_account=True
    #             ).search([
    #                 ('id', 'child_of', acc.id)
    #             ])

    #             total_balance = sum(
    #                 all_accounts.filtered(lambda a: a.account_type != 'view').mapped('balance')
    #             )

    #             lines.append((0, 0, {
    #                 'account_id': acc.id,
    #                 'account_chapter_id': acc.chapter_group_id.id,
    #                 'account_sub_chapter_id': acc.account_chapter_id.id,
    #                 'amt_minus_2': total_balance,
    #                 'seq': seq,
    #             }))

    #             seq += 1

    #         record.planning_line_ids = [(5, 0, 0)] + lines
    #         record.action_fetch_from_budget()

    def action_load_accounts(self):
        for record in self:

            target_year = record.fiscal_year_id.date_from.year - 2
            fiscal_year_minus_2 = self.env['account.fiscal.year'].sudo().search([
                ('date_to', '>=', date(target_year, 1, 1)),
                ('date_to', '<=', date(target_year, 12, 31)),
            ], limit=1)

            date_from = fiscal_year_minus_2.date_from
            date_to = fiscal_year_minus_2.date_to

           
            all_parent_accounts = self.env['account.account'].with_context(
                show_parent_account=True
            ).sudo().search([
                # ('child_ids', '!=', False),
                # ('parent_id', '=', False),
            ])

            def collect_accounts(accounts):
                """
                Recursively collect accounts to load.
                - If an account has show_in_re = True → include it, stop going deeper.
                - If an account has show_in_re = False → skip it, recurse into its children.
                - If an account has no children and show_in_re = False → don't include it.
                """
                result = self.env['account.account'].with_context(show_parent_account=True)
                for acc in accounts:
                    if acc.show_in_re:
                        result |= acc
                    else:
                        children = self.env['account.account'].with_context(
                            show_parent_account=True
                        ).sudo().search([
                            ('parent_id', '=', acc.id)
                        ])
                        if children:
                            result |= collect_accounts(children)
                return result

            accounts_to_load = collect_accounts(all_parent_accounts)

            # Sort by chapter_group sequence
            accounts_to_load = accounts_to_load.sorted(
                key=lambda acc: acc.chapter_group_id.sequence or 0
            )
            
            budget_category = record.budget_category or self.env.context.get('default_budget_category', 'general_budget')
            budget_types = self.env['budget.type'].search([('show_in', '=', budget_category)]).sorted(
                key=lambda bt: bt.sequence or 0)
            
            aml_obj = self.env['account.move.line'].sudo()
            lines = []
            seq = 1

            # For detail-based categories, FY-2 (amt_minus_2) and FY-1 (amt_minus_1)
            # are hidden in the UI and not used in totals. Skip the costly
            # move-line aggregation entirely for those categories.
            skip_minus_2 = budget_category in DETAIL_BASED_CATEGORIES
            ICP = self.env['ir.config_parameter'].sudo()
            if budget_category == 'technical_budget':
                param_key = 'tbip_budget_control.segment2_technical'
            elif budget_category == 'extra_budgetary_funds':
                param_key = 'tbip_budget_control.segment2_ebf'
            else:
                param_key = 'tbip_budget_control.segment2'
            default_segment2_id = ICP.get_param(param_key)
            default_segment2_id = int(default_segment2_id) if default_segment2_id and default_segment2_id.isdigit() else False

            for btype in budget_types:
                allowed_groups = btype.account_chapter_ids.ids
            
                filtered_accounts = accounts_to_load.filtered(
                    lambda acc: acc.account_chapter_id.id in allowed_groups
                )
            
                for acc in filtered_accounts:

                    if skip_minus_2:
                        total_balance = 0.0
                    else:
                        child_accounts = self.env['account.account'].with_context(
                            show_parent_account=True
                        ).sudo().search([
                            ('id', 'child_of', acc.id),
                            ('account_type', '!=', 'view'),
                        ])

                        if not child_accounts:

                            child_accounts = acc

                        domain = [
                            ('account_id', 'in', child_accounts.ids),
                            ('parent_state', '=', 'posted'),
                            ('date', '>=', date_from),
                            ('date', '<=', date_to),
                            ('company_id', '=', record.company_id.id),
                        ]

                        move_lines = aml_obj.search(domain)

                        if btype.segment_id and btype.segment_control == 'set':

                            def has_matching_segment(line, _btype=btype):
                                move = line.move_id
                                for i in range(1, 11):
                                    segment = getattr(move, f'segment{i}', False)

                                    if segment and segment.plan_id.id == _btype.segment_id.id:

                                        return True
                                return False

                            move_lines = move_lines.filtered(has_matching_segment)

                        elif btype.segment_id and btype.segment_control == 'not_set':


                            def has_matching_segment(line, _btype=btype):
                                move = line.move_id
                                for i in range(1, 11):

                                    segment = getattr(move, f'segment{i}', False)

                                    if segment and segment.plan_id.id == _btype.segment_id.id:

                                        return True
                                return False

                            move_lines = move_lines.filtered(lambda l: not has_matching_segment(l))

                        total_balance = sum(move_lines.mapped('balance'))

                    lines.append((0, 0, {
                        'account_id': acc.id,
                        'account_chapter_id': acc.chapter_group_id.id,
                        'account_sub_chapter_id': acc.account_chapter_id.id,
                        'amt_minus_2': total_balance,
                        'seq': seq,
                        'budget_type_id': btype.id, 
                        'segment2': default_segment2_id,

                    }))
    
                    seq += 1
            
            

            record.planning_line_ids = [(5, 0, 0)] + lines
            record.action_fetch_from_budget()
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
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
        except Exception:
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

            # header Organization: dynamic domain (technical budget -> technical organizations only)
            if field_name == 'segment1' and not node.xpath("ancestor::field"):
                node.set("domain", "segment1_domain")
                continue

            allowed_values = getattr(user, f'allowed_{field_name}_ids', self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids
            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res
    
    
    def action_download_planning_lines(self, line_filter=None, filename_prefix=None):
        """Export planning lines (one2many) to a downloadable Excel file.

        :param line_filter: optional callable(line) -> bool used to select
            which planning lines are exported. Defaults to excluding debt
            receipt / debt payment rows (those live in the DMFAS template).
        :param filename_prefix: optional filename prefix. Defaults to
            "Resource Envelope".
        """
        self.ensure_one()
        import base64
        import io

        try:
            import openpyxl
            from openpyxl.styles import (
                Font, PatternFill, Alignment, Border, Side, Protection
            )
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        lines = self.planning_line_ids
        if not lines:
            raise ValidationError(_('No planning lines found to export.'))

        # Default RE behaviour: exclude debt receipt / debt payment rows —
        # those are exported/imported through the separate DMFAS template.
        if line_filter is None:
            line_filter = lambda l: not l.budget_type_id.include_in_debt_template
        lines = lines.filtered(line_filter)
        if not lines:
            raise ValidationError(_('No matching planning lines found to export.'))

        fy = self.fiscal_year_id
        year = None
        if fy:
            if fy.date_from:
                year = fy.date_from.year
            elif fy.date_to:
                year = fy.date_to.year

        label_minus_2 = f"{year - 2} Actual"      if year else "FY-2 Actual"
        label_minus_1 = f"{year - 1} Approved"    if year else "FY-1 Approved"
        label_current = f"{year} Planned"          if year else "FY Planned"
        label_plus_1  = f"{year + 1} Projected"   if year else "FY+1 Projected"
        label_plus_2  = f"{year + 2} Projected"   if year else "FY+2 Projected"

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Planning Lines'

        # ── Styles ──────────────────────────────────────────────────────────────
        header_font   = Font(bold=True, color='FFFFFF', size=11, name='Arial')
        header_fill   = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        parent_font   = Font(bold=True, color='1F3864', size=10, name='Arial')
        parent_fill   = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')

        readonly_font = Font(name='Arial', size=10, color='333333')
        readonly_fill = PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid')

        editable_font = Font(name='Arial', size=10)
        editable_fill = PatternFill(start_color='FFFDE7', end_color='FFFDE7', fill_type='solid')

        note_font   = Font(italic=True, color='666666', size=10, name='Arial')
        legend_font = Font(bold=True, color='4472C4', size=10, name='Arial')

        thin_border = Border(
            left=Side(style='thin', color='D0D0D0'),
            right=Side(style='thin', color='D0D0D0'),
            top=Side(style='thin', color='D0D0D0'),
            bottom=Side(style='thin', color='D0D0D0'),
        )
        center    = Alignment(horizontal='center', vertical='center')
        right     = Alignment(horizontal='right',  vertical='center')
        left      = Alignment(horizontal='left',   vertical='center')
        left_wrap = Alignment(horizontal='left',   vertical='center', wrap_text=True)

        # ── Determine active segments (segment2 is exported separately as
        #    Source of Fund Code + Name, so we skip it here) ─────────────────────
        active_segments = []
        for i in range(1, 11):
            if i == 2:
                continue
            field = f'segment{i}'
            if any(getattr(line, field) for line in lines):
                active_segments.append(i)

        # ── Column index references (1-based) ────────────────────────────────────
        col_budget_type = 1
        col_group       = 2
        col_sub_group   = 3
        col_acc_code    = 4
        col_acc_name    = 5
        col_remarks     = 6
        col_sof_code    = 7
        col_sof_name    = 8
        seg_col_start   = 9
        amt_col_start   = seg_col_start + len(active_segments)
        amt_fields      = ['amt_minus_2', 'amt_minus_1', 'amt_current', 'amt_plus_1', 'amt_plus_2']

        # ── Header row ───────────────────────────────────────────────────────────
        fixed_headers   = ['Budget Type', 'Group', 'Sub Group', 'Account Code',
                        'Account Name', 'Remarks',
                        'Source of Fund Code', 'Source of Fund Name']
        segment_headers = [f'Segment {i}' for i in active_segments]
        amount_headers  = [label_minus_2, label_minus_1, label_current, label_plus_1, label_plus_2]
        all_headers     = fixed_headers + segment_headers + amount_headers

        for col_idx, header in enumerate(all_headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font      = header_font
            cell.fill      = header_fill
            cell.alignment = center
            cell.border    = thin_border
        ws.row_dimensions[1].height = 22

        # ── Data rows ────────────────────────────────────────────────────────────
        # Preserve the natural order of the one2many field — matches the order
        # shown in the Odoo form view exactly (governed by the model's _order).
        sorted_lines = lines

        parent_ids = set(
            lines.filtered(lambda l: l.parent_line_id).mapped('parent_line_id').ids
        )

        for row_idx, line in enumerate(sorted_lines, 2):
            is_computed_row = line.id in parent_ids

            row_font = parent_font if is_computed_row else readonly_font
            row_fill = parent_fill if is_computed_row else readonly_fill

            # Budget Type
            bt_cell = ws.cell(row=row_idx, column=col_budget_type,
                            value=line.budget_type_id.name or '')
            bt_cell.font = row_font; bt_cell.fill = row_fill
            bt_cell.border = thin_border; bt_cell.alignment = left

            # Group
            grp_cell = ws.cell(row=row_idx, column=col_group,
                            value=line.account_chapter_id.name or '')
            grp_cell.font = row_font; grp_cell.fill = row_fill
            grp_cell.border = thin_border; grp_cell.alignment = left

            # Sub Group
            sub_cell = ws.cell(row=row_idx, column=col_sub_group,
                            value=line.account_sub_chapter_id.name or '')
            sub_cell.font = row_font; sub_cell.fill = row_fill
            sub_cell.border = thin_border; sub_cell.alignment = left

            # Account Code
            account = line.with_context(show_parent_account=True).sudo().account_id
            acc_code  = account.code if account else ''
            code_cell = ws.cell(row=row_idx, column=col_acc_code, value=acc_code)
            code_cell.font = row_font; code_cell.fill = row_fill
            code_cell.border = thin_border; code_cell.alignment = left

            # Account Name (indented by level)
            indent    = '  ' * (line.level or 0)
            acc_name  = account.name if account else ''
            name_cell = ws.cell(row=row_idx, column=col_acc_name,
                                value=f"{indent}{acc_name}")
            name_cell.font = row_font; name_cell.fill = row_fill
            name_cell.border = thin_border; name_cell.alignment = left

            # Remarks (read-only)
            rem_cell = ws.cell(row=row_idx, column=col_remarks,
                            value=line.remarks or '')
            rem_cell.font      = row_font
            rem_cell.fill      = row_fill
            rem_cell.border    = thin_border
            rem_cell.alignment = left_wrap

            # Source of Fund Code (editable, segment2.code)
            sof_code_val = line.segment2.code if line.segment2 else ''
            sof_code_cell = ws.cell(row=row_idx, column=col_sof_code,
                                    value=sof_code_val)
            if is_computed_row:
                sof_code_cell.font = parent_font
                sof_code_cell.fill = parent_fill
            else:
                sof_code_cell.font = editable_font
                sof_code_cell.fill = editable_fill
            sof_code_cell.border    = thin_border
            sof_code_cell.alignment = left

            # Source of Fund Name (editable, segment2.name)
            sof_name_val = line.segment2.name if line.segment2 else ''
            sof_name_cell = ws.cell(row=row_idx, column=col_sof_name,
                                    value=sof_name_val)
            if is_computed_row:
                sof_name_cell.font = parent_font
                sof_name_cell.fill = parent_fill
            else:
                sof_name_cell.font = editable_font
                sof_name_cell.fill = editable_fill
            sof_name_cell.border    = thin_border
            sof_name_cell.alignment = left

            # Other segment columns (read-only)
            for seg_offset, seg_num in enumerate(active_segments):
                seg_val  = getattr(line, f'segment{seg_num}')
                seg_cell = ws.cell(
                    row=row_idx,
                    column=seg_col_start + seg_offset,
                    value=seg_val.name if seg_val else ''
                )
                seg_cell.font = row_font; seg_cell.fill = row_fill
                seg_cell.border = thin_border; seg_cell.alignment = left

            # Amount columns (all editable except parent/computed rows)
            for amt_offset, amt_field in enumerate(amt_fields):
                val      = getattr(line, amt_field, 0.0) or 0.0
                val_cell = ws.cell(
                    row=row_idx,
                    column=amt_col_start + amt_offset,
                    value=val
                )
                val_cell.number_format = '#,##0.00'
                val_cell.border    = thin_border
                val_cell.alignment = right

                if is_computed_row:
                    val_cell.font = parent_font
                    val_cell.fill = parent_fill
                else:
                    val_cell.font = editable_font
                    val_cell.fill = editable_fill

        # ── Instructions block ───────────────────────────────────────────────────
        last_data_row = len(lines) + 1
        note_row      = last_data_row + 2

        legend_cell      = ws.cell(row=note_row, column=1, value='INSTRUCTIONS:')
        legend_cell.font = legend_font

        instructions = [
            'Enter numeric values only in the amount columns (yellow cells).',
            'Grey cells are descriptors used for row matching — read-only.',
            'Blue rows are parent accounts whose totals are auto-calculated.',
            'Account codes in column D must not be changed (used for import matching).',
            'Source of Fund Code and Name are editable — the Code takes precedence on import.',
            'Only numeric values accepted in amount cells. Text or special characters will cause import errors.',
            f'Amounts represent values for fiscal year: {self.fiscal_year_id.name or ""}',
        ]
        for i, text in enumerate(instructions):
            cell      = ws.cell(row=note_row + 1 + i, column=1, value=f'  • {text}')
            cell.font = note_font

        legend_row = note_row + len(instructions) + 2

        samp_edit      = ws.cell(row=legend_row,     column=1, value='  Editable cell (enter values here)')
        samp_edit.fill = editable_fill
        samp_edit.font = note_font

        samp_ro        = ws.cell(row=legend_row + 1, column=1, value='  Read-only cell (descriptor)')
        samp_ro.fill   = readonly_fill
        samp_ro.font   = note_font

        samp_par       = ws.cell(row=legend_row + 2, column=1, value='  Parent / subtotal row (auto-calculated)')
        samp_par.fill  = parent_fill
        samp_par.font  = note_font

        # ── Cell Protection ──────────────────────────────────────────────────────
        unlocked = Protection(locked=False)
        locked   = Protection(locked=True)

        for col_idx in range(1, len(all_headers) + 1):
            ws.cell(row=1, column=col_idx).protection = locked

        for row_idx, line in enumerate(sorted_lines, 2):
            is_computed_row = line.id in parent_ids

            # Descriptor + segment columns: Source of Fund Code/Name are editable
            # (non-parent rows). Everything else stays locked.
            for c in range(1, amt_col_start):
                if c in (col_sof_code, col_sof_name) and not is_computed_row:
                    ws.cell(row=row_idx, column=c).protection = unlocked
                else:
                    ws.cell(row=row_idx, column=c).protection = locked

            # All amount cells are editable except on parent/computed rows.
            for amt_offset in range(len(amt_fields)):
                cell = ws.cell(row=row_idx, column=amt_col_start + amt_offset)
                cell.protection = locked if is_computed_row else unlocked

        for r in range(last_data_row + 2, legend_row + 4):
            for c in range(1, len(all_headers) + 1):
                ws.cell(row=r, column=c).protection = locked

        ws.protection.sheet         = True
        ws.protection.formatCells   = False
        ws.protection.formatColumns = False
        ws.protection.formatRows    = False

        # ── Column widths ────────────────────────────────────────────────────────
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_budget_type)].width = 18
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_group)].width       = 18
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_sub_group)].width   = 22
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_acc_code)].width    = 14
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_acc_name)].width    = 38
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_remarks)].width     = 35
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_sof_code)].width    = 18
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_sof_name)].width    = 28

        for seg_offset in range(len(active_segments)):
            col_letter = openpyxl.utils.get_column_letter(seg_col_start + seg_offset)
            ws.column_dimensions[col_letter].width = 20

        for amt_offset in range(len(amt_fields)):
            col_letter = openpyxl.utils.get_column_letter(amt_col_start + amt_offset)
            ws.column_dimensions[col_letter].width = 20

        ws.freeze_panes = ws.cell(row=2, column=1)

        output    = io.BytesIO()
        wb.save(output)
        file_data = base64.b64encode(output.getvalue())


        filename   = f"{filename_prefix or 'Resource Envelope'} - {self.name}.xlsx"
        attachment = self.env['ir.attachment'].create({
            'name':     filename,
            'type':     'binary',
            'datas':    file_data,
            'mimetype': 'application/vnd.openxmlformats-'
                        'officedocument.spreadsheetml.sheet',
        })
        return {
            'type':   'ir.actions.act_url',
            'url':    f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
    
    def action_open_import_wizard(self):
        """Open the Excel import wizard."""
        self.ensure_one()
        if not self.planning_line_ids:
            raise ValidationError(
                _('Please generate the resource envelope first before importing.')
            )
        return {
            'name': _('Import Budget Data'),
            'type': 'ir.actions.act_window',
            'res_model': 'budget.planning.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_planning_id': self.id,
            },
        }

    def action_export_re_template(self):
        """RE template — all rows EXCEPT budget types flagged for the DMFAS
        (debt) template."""
        self.ensure_one()
        return self.action_download_planning_lines()

    def action_export_dmfas_template(self):
        """DMFAS template — ONLY rows whose budget type is flagged
        'Include in Debt Template'."""
        self.ensure_one()
        dmfas_filter = lambda l: l.budget_type_id.include_in_debt_template
        return self.action_download_planning_lines(
            line_filter=dmfas_filter,
            filename_prefix='DMFAS Data',
        )

    def action_open_dmfas_import_wizard(self):
        """Open the import wizard for the DMFAS template. Reuses the same
        wizard — it matches rows by Account Code, so it only touches the
        debt rows present in the uploaded DMFAS file."""
        self.ensure_one()
        if not self.planning_line_ids:
            raise ValidationError(
                _('Please generate the resource envelope first before importing.')
            )
        return {
            'name': _('Import DMFAS Data'),
            'type': 'ir.actions.act_window',
            'res_model': 'budget.planning.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_planning_id': self.id,
            },
        }
    



class BudgetPlanningLine(models.Model):
    _name = "budget.planning.line"
    _description = "Budget Planning Line"
    _order = "seq, id"
    _rec_name = "planning_id"



    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', store=True, readonly=True,default=lambda self: self.env.company)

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
    amt_minus_2 = fields.Monetary(string="FY-2")
    amt_minus_1 = fields.Monetary(string="FY-1")
    amt_current = fields.Monetary(string="FY",compute='_compute_amt_current',inverse='_inverse_amt_current',store=True, recursive=True,)
    amt_plus_1 = fields.Monetary(string="FY+1",compute='_compute_future_amounts',inverse='_inverse_future_amounts',store=True, recursive=True,)
    amt_plus_2 = fields.Monetary(string="FY+2",compute='_compute_future_amounts',inverse='_inverse_future_amounts',store=True, recursive=True,)

    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    
    allowed_chapter_ids = fields.Many2many(
        related='budget_type_id.account_chapter_ids',
        string="Allowed Chapters", store=False,
    )
    account_id = fields.Many2one(
        "account.account",
        string="Account",domain="[('company_ids', 'in', [company_id]),('account_chapter_id', 'in', allowed_chapter_ids)]",
    context={'show_parent_account': True}

    )
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    planning_id = fields.Many2one('budget.planning', string="Budget Planning")
    budget_category = fields.Selection(
        related='planning_id.budget_category',
        string="Budget Category",
        store=True,
        readonly=True,
        index=True,
    )

    label_minus_2 = fields.Char(compute='_compute_fy_labels', store=False)
    label_minus_1 = fields.Char(compute='_compute_fy_labels', store=False)
    label_current = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_1 = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_2 = fields.Char(compute='_compute_fy_labels', store=False)
    sequence = fields.Integer(default=10, string="Sequence")
    accounts_control = fields.Boolean("Control Accounts")
    parent_line_id = fields.Many2one(
    'budget.planning.line',
    string="Parent Line"
        )
    parent_line_id = fields.Many2one('budget.planning.line', string="Parent Line")
    level = fields.Integer(default=0)

    accounts_control = fields.Boolean(default=False)
    has_children = fields.Boolean(compute="_compute_has_children")

    indent_name = fields.Char(compute="_compute_indent_name")
    seq=fields.Integer(string="Line No.")
    budget_type_id=fields.Many2one('budget.type',string="Budget Type")
    remarks=fields.Char(string="Remarks")

    detail_line_ids = fields.One2many(
        'budget.planning.line.detail',
        'parent_line_id',
        string="Details",
    )
    has_details = fields.Boolean(
        compute='_compute_has_details',
        store=True,
        help="True when this planning line has detail rows. Used to "
             "make the FY / FY+1 / FY+2 columns readonly because their "
             "values are rolled up from detail_line_ids.",
    )

    planning_state = fields.Selection(
        related='planning_id.state',
        string="Planning Status",
        store=True,
        readonly=True,
    )

    def action_fetch_previous_year_amounts(self):
        self.ensure_one()

        # ---------- amt_minus_1: from previous year's planning of same category ----------
        current_category = self.planning_id.budget_category
        prev_year = self.env['account.fiscal.year'].search([
            ('date_to', '<', self.planning_id.fiscal_year_id.date_from),
        ], order='date_to desc', limit=1)
        prev_planning = self.env['budget.planning'].search([
            ('fiscal_year_id', '=', prev_year.id),
            ('budget_category', '=', current_category),
        ], limit=1)
        if not prev_planning:
            raise UserError(_("No previous-year planning found for the same Budget Category."))

        seg_fields = [f'segment{i}' for i in range(1, 11)]
        fields_to_read = ['account_id', 'amt_current'] + seg_fields

        prev_data = self.env['budget.planning.line.detail'].search_read(
            [('parent_line_id.planning_id', '=', prev_planning.id)],
            fields_to_read,
        )

        def m2o_id(v):
            return v[0] if v else False

        prev_map = {}
        for d in prev_data:
            key = (m2o_id(d['account_id']),) + tuple(m2o_id(d[f]) for f in seg_fields)
            prev_map[key] = prev_map.get(key, 0.0) + d['amt_current']

        # ---------- amt_minus_2: from posted journal entries in FY-2 (account + segments) ----------
        fy_minus_2 = self.env['account.fiscal.year'].search([
            ('date_to', '<', prev_year.date_from),
        ], order='date_to desc', limit=1) if prev_year else False

        parent_account_id = self.account_id.id if self.account_id else False

        # Map each "effective" account (the one a detail row will look up by) to
        # all the actual posting accounts (itself + descendants) where journal
        # entries actually live. Parent group accounts don't hold transactions
        # themselves; their balance comes from their children.
        effective_to_posting = {}     # effective_acc_id -> set(posting_acc_ids)
        posting_to_effective = {}     # posting_acc_id -> effective_acc_id

        for cur in self.detail_line_ids:
            eff_acc = cur.account_id.id or parent_account_id
            if not eff_acc or eff_acc in effective_to_posting:
                continue
            descendants = self.env['account.account'].with_context(
                show_parent_account=True
            ).sudo().search([
                ('id', 'child_of', eff_acc),
                ('account_type', '!=', 'view'),
            ])
            ids = set(descendants.ids) or {eff_acc}
            effective_to_posting[eff_acc] = ids
            for pid in ids:
                posting_to_effective[pid] = eff_acc

        minus_2_by_combo = {}
        if fy_minus_2 and posting_to_effective:
            move_lines = self.env['account.move.line'].sudo().search([
                ('account_id', 'in', list(posting_to_effective.keys())),
                ('parent_state', '=', 'posted'),
                ('date', '>=', fy_minus_2.date_from),
                ('date', '<=', fy_minus_2.date_to),
                ('company_id', '=', self.company_id.id),
            ])
            for ml in move_lines:
                eff_acc = posting_to_effective.get(ml.account_id.id)
                if not eff_acc:
                    continue
                move = ml.move_id
                key = (eff_acc,) + tuple(
                    getattr(move, f, False).id if getattr(move, f, False) else False
                    for f in seg_fields
                )
                minus_2_by_combo[key] = minus_2_by_combo.get(key, 0.0) + ml.balance

        # ---------- Apply both updates per row ----------
        minus_1_updates = {}
        minus_2_updates = {}
        for cur in self.detail_line_ids:
            # amt_minus_1: detail's own account + segments
            key_minus_1 = (cur.account_id.id,) + tuple(cur[f].id for f in seg_fields)
            new_minus_1 = prev_map.get(key_minus_1, 0.0)
            if cur.amt_minus_1 != new_minus_1:
                minus_1_updates.setdefault(new_minus_1, []).append(cur.id)

            # amt_minus_2: detail's account, fall back to parent line's account
            effective_acc = cur.account_id.id or parent_account_id
            if effective_acc:
                key_minus_2 = (effective_acc,) + tuple(cur[f].id for f in seg_fields)
                new_minus_2 = abs(minus_2_by_combo.get(key_minus_2, 0.0))
                if cur.amt_minus_2 != new_minus_2:
                    minus_2_updates.setdefault(new_minus_2, []).append(cur.id)

        Detail = self.env['budget.planning.line.detail']
        for value, ids in minus_1_updates.items():
            Detail.browse(ids).write({'amt_minus_1': value})
        for value, ids in minus_2_updates.items():
            Detail.browse(ids).write({'amt_minus_2': value})

        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.depends('detail_line_ids')
    def _compute_has_details(self):
        for rec in self:
            rec.has_details = bool(rec.detail_line_ids)

    def _compute_indent_name(self):
        for rec in self:
            account = rec.account_id.with_context(show_parent_account=True)
            indent = ' ' * rec.level
            code = account.code or ''
            name = account.name or ''
            rec.indent_name = f"{indent}{code} {name}"

    def _compute_has_children(self):
        Account = self.env['account.account'].with_context(show_parent_account=True)
        for rec in self:
            rec.has_children = bool(Account.search_count([
                ('parent_id', '=', rec.account_id.id)
            ]))


    # @api.constrains(
    #     'account_chapter_id', 'account_sub_chapter_id', 'account_id',
    #     'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    #     'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
    #     'planning_id'
    # )
    # def _check_duplicate_lines(self):
    #     for rec in self:
    #         domain = [
    #             ('id', '!=', rec.id),
    #             ('planning_id', '=', rec.planning_id.id),
    #             ('account_chapter_id', '=', rec.account_chapter_id.id),
    #             ('account_sub_chapter_id', '=', rec.account_sub_chapter_id.id),
    #             ('account_id', '=', rec.account_id.id),
    #         ]
    #
    #         for i in range(1, 11):
    #             domain.append((f'segment{i}', '=', rec[f'segment{i}'].id))
    #
    #         duplicate = self.search(domain, limit=1)
    #         if duplicate:
    #             raise ValidationError("Duplicate line detected with same Account, Chapter and Segments.")

    @api.depends('planning_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.planning_id.fiscal_year_id
            year = None
            if fy:
                # Use date_from to get the fiscal year
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            rec.label_minus_2 = f"{year - 2} Actual Amount"  if year else "FY-2 Actual Amount"
            rec.label_minus_1 = f"{year - 1} Approved Amount"  if year else "FY-1 Approved Amount"
            rec.label_current = f"{year} Planned Amount"        if year else "FY Planned Amount"
            rec.label_plus_1  = f"{year + 1} Projected Amount" if year else "FY+1 Projected Amount"
            rec.label_plus_2  = f"{year + 2} Projected Amount" if year else "FY+2 Projected Amount"


    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)]
            rec.account_chapter_domain = json.dumps(domain)






    def action_load_child_accounts(self):
        for line in self:
    
            fiscal_year = line.planning_id.fiscal_year_id

            # For detail-based categories we don't compute FY-2 balances at all
            # (amt_minus_2 column is hidden for those categories).
            skip_minus_2 = line.planning_id.budget_category in DETAIL_BASED_CATEGORIES

            date_from = False
            date_to = False
            if not skip_minus_2:
                target_year = fiscal_year.date_from.year - 2

                fiscal_year_minus_2 = self.env['account.fiscal.year'].sudo().search([
                    ('date_to', '>=', date(target_year, 1, 1)),
                    ('date_to', '<=', date(target_year, 12, 31)),
                ], limit=1)

                if not fiscal_year_minus_2:
                    continue

                date_from = fiscal_year_minus_2.date_from
                date_to = fiscal_year_minus_2.date_to
    
            if not line.account_id:
                continue
    
            line.accounts_control = True
            planning = line.planning_id
    
            child_accounts = self.env['account.account'].with_context(
                show_parent_account=True
            ).search([
                ('parent_id', '=', line.account_id.id)
            ])
    
            child_accounts = child_accounts.sorted(
                key=lambda acc: acc.chapter_group_id.sequence or 0
            )
    
            existing_accounts = planning.planning_line_ids.mapped('account_id').ids
            child_accounts = child_accounts.filtered(
                lambda acc: acc.id not in existing_accounts
            )
    
            if not child_accounts:
                continue
    
            ordered_lines = planning.planning_line_ids.sorted(
                key=lambda l: (l.seq, l.id)
            )
    
            for idx, l in enumerate(ordered_lines):
                l.seq = idx + 1
    
            clicked_index = list(ordered_lines).index(line)
            lines_after = ordered_lines[clicked_index + 1:]
    
            offset = len(child_accounts)
    
            for after_line in lines_after:
                after_line.seq += offset
    
            base_seq = line.seq
    
            for i, child in enumerate(child_accounts):

                if skip_minus_2:
                    total_balance = 0.0
                else:
                    all_accounts = self.env['account.account'].with_context(
                        date_from=date_from,
                        date_to=date_to,
                        state='posted',
                        strict_range=True,
                        show_parent_account=True
                    ).search([
                        ('id', 'child_of', child.id)
                    ])

                    total_balance = sum(
                        all_accounts.filtered(lambda a: a.account_type != 'view').mapped('balance')
                    )
    
                self.env['budget.planning.line'].create({
                    'account_id': child.id,
                    'account_chapter_id': child.chapter_group_id.id,
                    'account_sub_chapter_id': child.account_chapter_id.id,
                    'planning_id': planning.id,
                    'seq': base_seq + i + 1,
                    'parent_line_id': line.id,
                    'level': line.level + 1,
                    'amt_minus_2': total_balance,
                })
    
            
            #Only for top-most parent with no group
            if line.level == 0 and not line.account_chapter_id and not line.account_sub_chapter_id:
                max_seq = max(planning.planning_line_ids.mapped('seq'))
                line.seq = max_seq + 1
                
            planning.action_fetch_from_budget()






    def action_remove_child_accounts(self):
        for line in self:
            planning = line.planning_id
            line.accounts_control = False

            all_lines = planning.planning_line_ids

            # 🔁 recursive function
            def get_all_children(parent):
                children = all_lines.filtered(
                    lambda l: l.parent_line_id.id == parent.id
                )
                result = children
                for child in children:
                    result |= get_all_children(child)
                return result

            child_lines = get_all_children(line)

            if not child_lines:
                continue

            if any(
                child.amt_current != 0 or
                child.amt_plus_1 != 0 or
                child.amt_plus_2 != 0
                for child in child_lines
            ):
                raise ValidationError(
                    "Child accounts contain valuess!"
                )

            child_lines.unlink()

            # resequence
            ordered_lines = planning.planning_line_ids.sorted(
                key=lambda l: (l.sequence, l.id)
            )

            for idx, l in enumerate(ordered_lines):
                l.sequence = (idx + 1) * 10


    
    
    
    # @api.depends(
    # 'planning_id.planning_line_ids.parent_line_id',
    # 'planning_id.planning_line_ids.amt_current',
    # )
    # def _compute_amt_current(self):
    #     for rec in self:
    #         direct_children = rec.planning_id.planning_line_ids.filtered(
    #             lambda l: l.parent_line_id.id == rec.id
    #         )
    #         if not direct_children:
    #             continue
    #
    #         income = sum(direct_children.filtered(
    #             lambda l: l.account_sub_chapter_id.chapter_type in ('income', 'debt_receipt')
    #         ).mapped('amt_current'))
    #
    #         expense = sum(direct_children.filtered(
    #             lambda l: l.account_sub_chapter_id.chapter_type in ('expense', 'debt_payment')
    #         ).mapped('amt_current'))
    #
    #         if income:
    #             rec.amt_current = abs(income) - abs(expense)
    #         elif expense:
    #             rec.amt_current = abs(expense)
    #
    # def _inverse_amt_current(self):
    #     pass
    #
    #
    # @api.depends(
    #     'planning_id.planning_line_ids.parent_line_id',
    #     'planning_id.planning_line_ids.amt_plus_1',
    #     'planning_id.planning_line_ids.amt_plus_2',
    # )
    # def _compute_future_amounts(self):
    #     for rec in self:
    #         direct_children = rec.planning_id.planning_line_ids.filtered(
    #             lambda l: l.parent_line_id.id == rec.id
    #         )
    #         if not direct_children:
    #             continue
    #
    #         income_lines = direct_children.filtered(
    #             lambda l: l.account_sub_chapter_id.chapter_type in ('income', 'debt_receipt')
    #         )
    #         expense_lines = direct_children.filtered(
    #             lambda l: l.account_sub_chapter_id.chapter_type in ('expense', 'debt_payment')
    #         )
    #
    #         if income_lines:
    #             rec.amt_plus_1 = abs(sum(income_lines.mapped('amt_plus_1'))) - abs(sum(expense_lines.mapped('amt_plus_1')))
    #             rec.amt_plus_2 = abs(sum(income_lines.mapped('amt_plus_2'))) - abs(sum(expense_lines.mapped('amt_plus_2')))
    #         elif expense_lines:
    #             rec.amt_plus_1 = abs(sum(expense_lines.mapped('amt_plus_1')))
    #             rec.amt_plus_2 = abs(sum(expense_lines.mapped('amt_plus_2')))
    #
    # def _inverse_future_amounts(self):
    #     pass


    
    @api.depends(
    'planning_id.planning_line_ids.parent_line_id',
    'planning_id.planning_line_ids.amt_current',
    'detail_line_ids.amt_current',
    )
    def _compute_amt_current(self):
    
        def get_rollup(line, all_lines):
            """Recursively get income and expense from all descendants that have account_sub_chapter_id set."""
            direct_children = all_lines.filtered(lambda l: l.parent_line_id.id == line.id)
    
            income = 0.0
            expense = 0.0
    
            for child in direct_children:
                chapter_type = child.account_sub_chapter_id.chapter_type
    
                if chapter_type in ('income', 'debt_receipt'):
                    income += abs(child.amt_current)
                elif chapter_type in ('expense', 'debt_payment'):
                    expense += abs(child.amt_current)
                else:
                    
                    child_income, child_expense = get_rollup(child, all_lines)
                    income += child_income
                    expense += child_expense
    
            return income, expense
    
        for rec in self:
            # Detail-level rollup takes precedence: if detail rows exist, the
            # parent line's amt_current is the sum of detail amt_current values.
            if rec.detail_line_ids:
                rec.amt_current = sum(rec.detail_line_ids.mapped('amt_current'))
                continue

            all_lines = rec.planning_id.planning_line_ids
            direct_children = all_lines.filtered(lambda l: l.parent_line_id.id == rec.id)
    
            if not direct_children:
                continue
    
            income, expense = get_rollup(rec, all_lines)
    
            if income:
                rec.amt_current = income - expense
            elif expense:
                rec.amt_current = expense
    
    def _inverse_amt_current(self):
        pass
    
    
    @api.depends(
        'planning_id.planning_line_ids.parent_line_id',
        'planning_id.planning_line_ids.amt_plus_1',
        'planning_id.planning_line_ids.amt_plus_2',
        'detail_line_ids.amt_plus_1',
        'detail_line_ids.amt_plus_2',
    )
    def _compute_future_amounts(self):
    
        def get_rollup(line, all_lines):
            """Recursively get income and expense from all descendants that have account_sub_chapter_id set."""
            direct_children = all_lines.filtered(lambda l: l.parent_line_id.id == line.id)
    
            income_1 = expense_1 = 0.0
            income_2 = expense_2 = 0.0
    
            for child in direct_children:
                chapter_type = child.account_sub_chapter_id.chapter_type
    
                if chapter_type in ('income', 'debt_receipt'):
                    income_1 += abs(child.amt_plus_1)
                    income_2 += abs(child.amt_plus_2)
                elif chapter_type in ('expense', 'debt_payment'):
                    expense_1 += abs(child.amt_plus_1)
                    expense_2 += abs(child.amt_plus_2)
                else:
                    
                    ci1, ce1, ci2, ce2 = get_rollup(child, all_lines)
                    income_1  += ci1
                    expense_1 += ce1
                    income_2  += ci2
                    expense_2 += ce2
    
            return income_1, expense_1, income_2, expense_2
    
        for rec in self:
            # Detail-level rollup takes precedence: if detail rows exist, the
            # parent line's future amounts are the sums of detail future values.
            if rec.detail_line_ids:
                rec.amt_plus_1 = sum(rec.detail_line_ids.mapped('amt_plus_1'))
                rec.amt_plus_2 = sum(rec.detail_line_ids.mapped('amt_plus_2'))
                continue

            all_lines = rec.planning_id.planning_line_ids
            direct_children = all_lines.filtered(lambda l: l.parent_line_id.id == rec.id)
    
            if not direct_children:
                continue
    
            income_1, expense_1, income_2, expense_2 = get_rollup(rec, all_lines)
    
            if income_1 or income_2:
                rec.amt_plus_1 = income_1 - expense_1
                rec.amt_plus_2 = income_2 - expense_2
            elif expense_1 or expense_2:
                rec.amt_plus_1 = expense_1
                rec.amt_plus_2 = expense_2
    
    def _inverse_future_amounts(self):
        pass
    
    
    @api.onchange('account_id')
    def _onchange_account_id(self):
        for rec in self:
            if rec.account_id:
                account = rec.account_id.with_context(show_parent_account=True)
    
                rec.account_chapter_id = account.chapter_group_id.id if account.chapter_group_id else False
                rec.account_sub_chapter_id = account.account_chapter_id.id if account.account_chapter_id else False
            else:
                rec.account_chapter_id = False
                rec.account_sub_chapter_id = False

    def action_open_details(self):
        """Open the current planning line in a dedicated Details form view.

        Used by the '> Details' button shown on Extra Budgetary Funds
        planning lines. The details form exposes the segment-level
        breakdown via the detail_line_ids One2many.
        """
        self.ensure_one()
        view = self.env.ref(
            'tbip_budget_control.view_budget_planning_line_details_form'
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Planning Line Details'),
            'res_model': 'budget.planning.line',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'context': dict(self.env.context, form_view_ref=view.id),
        }
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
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

        return res
    
    def action_export_budget_planning_template(self):
        """
        Export the detail lines (budget.planning.line.detail) for this
        planning line to a downloadable Excel file.

        Opens the detail import wizard in export mode — the wizard's
        action_export() method handles the actual file generation.
        No detail records are required; the template can be downloaded
        for an empty line and filled in offline.
        """
        self.ensure_one()
        wizard = self.env['budget.planning.line.detail.import.wizard'].create({
            'planning_line_id': self.id,
        })
        return wizard.action_export()

    def action_open_import_wizard(self):
        """
        Open the Excel import wizard for budget.planning.line.detail records
        linked to this planning line.
        """
        self.ensure_one()
        wizard = self.env['budget.planning.line.detail.import.wizard'].create({
            'planning_line_id': self.id,
        })
        return {
            'name': _('Import Planning Line Details'),
            'type': 'ir.actions.act_window',
            'res_model': 'budget.planning.line.detail.import.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'view_id': self.env.ref(
                'tbip_budget_control'
                '.view_budget_planning_line_detail_import_wizard_form'
            ).id,
            'target': 'new',
        }


class BudgetPlanningLineDetail(models.Model):
    _name = "budget.planning.line.detail"
    _description = "Budget Planning Line Detail"
    _rec_name = "planning_id"
    _order = "id"

    parent_line_id = fields.Many2one(
        'budget.planning.line',
        string="Planning Line",
        required=True,
        ondelete='cascade',
        index=True,
    )
    planning_id = fields.Many2one(
        'budget.planning',
        related='parent_line_id.planning_id',
        store=True,
        readonly=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='parent_line_id.company_id',
        store=True,
        readonly=True,
    )
    budget_category = fields.Selection(
        related='parent_line_id.planning_id.budget_category',
        string="Budget Category",
        store=True,
        readonly=True,
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1",required=True)
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    parent_account_id = fields.Many2one(
        'account.account',
        related='parent_line_id.account_id',
        store=True,
        readonly=True,
        string="Parent Account"
    )

    account_id = fields.Many2one(
        'account.account',
        string="Account",
        domain="""
                [
                    ('company_ids', 'in', [company_id]),
                    '|',
                    ('parent_id', '=', parent_account_id),
                    ('id', '=', parent_account_id)
                ]
            """,
        context={'show_parent_account': True},required=True
    )

    amt_minus_2 = fields.Monetary(string="FY-2")
    amt_minus_1 = fields.Monetary(string="FY-1")
    amt_current = fields.Monetary(string="FY")
    amt_plus_1 = fields.Monetary(string="FY+1")
    amt_plus_2 = fields.Monetary(string="FY+2")

    label_minus_2 = fields.Char(compute='_compute_fy_labels', store=False)
    label_minus_1 = fields.Char(compute='_compute_fy_labels', store=False)
    label_current = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_1 = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_2 = fields.Char(compute='_compute_fy_labels', store=False)

    arrears = fields.Monetary(string="Arrears")
    surplus = fields.Monetary(string="Surplus")


    @api.onchange('parent_line_id')
    def _onchange_parent_line_id(self):
        for rec in self:
            parent = rec.parent_line_id._origin or rec.parent_line_id
    
            if parent:
                rec.segment1 = parent.planning_id.segment1
                rec.account_id = parent.account_id

                if not rec.segment2:
                    category = parent.planning_id.budget_category
                    if category in ('technical_budget', 'extra_budgetary_funds'):
                        key = (
                            'tbip_budget_control.segment2_technical'
                            if category == 'technical_budget'
                            else 'tbip_budget_control.segment2_ebf'
                        )
                        v = self.env['ir.config_parameter'].sudo().get_param(key)
                        if v and v.isdigit():
                            rec.segment2 = int(v)

    

    @api.depends('parent_line_id.planning_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.parent_line_id.planning_id.fiscal_year_id
            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            rec.label_minus_2 = f"{year - 2} Actual Amount" if year else "FY-2 Actual Amount"
            rec.label_minus_1 = f"{year - 1} Approved Amount" if year else "FY-1 Approved Amount"
            rec.label_current = f"{year} Planned Amount" if year else "FY Planned Amount"
            rec.label_plus_1 = f"{year + 1} Projected Amount" if year else "FY+1 Projected Amount"
            rec.label_plus_2 = f"{year + 2} Projected Amount" if year else "FY+2 Projected Amount"

    @api.constrains('account_id', 'parent_line_id')
    def _check_account_is_child_of_parent(self):
        # Group records by their parent line's account to dedupe searches
        cache = {}  # parent_account_id -> set of valid descendant ids

        for rec in self:
            if not rec.account_id or not rec.parent_line_id.account_id:
                continue

            parent_acc_id = rec.parent_line_id.account_id.id

            if parent_acc_id not in cache:
                cache[parent_acc_id] = set(self.env['account.account'].with_context(
                    show_parent_account=True
                ).search([('id', 'child_of', parent_acc_id)]).ids)

            if rec.account_id.id not in cache[parent_acc_id]:
                raise ValidationError(_(
                    "Selected account is not a child of the planning line's account."
                ))


    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'segment2' in fields_list and not res.get('segment2'):
            category = self.env.context.get('default_budget_category')
            if category in ('technical_budget', 'extra_budgetary_funds'):
                ICP = self.env['ir.config_parameter'].sudo()
                key = (
                    'tbip_budget_control.segment2_technical'
                    if category == 'technical_budget'
                    else 'tbip_budget_control.segment2_ebf'
                )
                v = ICP.get_param(key)
                if v and v.isdigit():
                    res['segment2'] = int(v)
        return res