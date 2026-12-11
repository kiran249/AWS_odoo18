from odoo import api, fields, models, _
from odoo.exceptions import ValidationError,UserError
from odoo.tools.float_utils import float_compare,float_is_zero
import json
from lxml import etree
from datetime import date
from dateutil.relativedelta import relativedelta




class BudgetSupplimentary(models.Model):
    _name = 'budget.supplimentary'
    _description = 'Budget Supplimentary'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default='New', copy=False, readonly=True, index=True)
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
           
        ],
        string='Status', default='draft', copy=False, tracking=True)
    company_id = fields.Many2one('res.company', string='Company',default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', store=True,readonly=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year', required=True,tracking=True)
    to_t1 = fields.Many2many('account.analytic.account',string='Tier1(To)')
    available_to_t1_ids = fields.Many2many('account.analytic.account',compute="_compute_available_to_t1_ids")
    contigency_balance = fields.Monetary(string="Contingency Balance",currency_field="currency_id",compute="_compute_special_balances",store=False)
    undistributed_balance = fields.Monetary(string="Undistributed Balance",currency_field="currency_id",compute="_compute_special_balances",store=False)
    supplimentary_t1_ids=fields.One2many('budget.supplimentary.t1.line','supplimentary_id',string="TO T1 Lines")
    finance_line_ids=fields.One2many('budget.supplimentary.finance.line','supplimentary_id',string="Finance Lines")
    advanced_contigency = fields.Monetary(string='Advanced Contigency', currency_field='currency_id',compute="_compute_advanced_contigency",store=False)
    financed_by_supplimentary=fields.Monetary(string='To be Financed By Supplimentary', currency_field='currency_id',compute="_compute_financed_by_supplimentary",store=True)    
    total_financing_requirement=fields.Monetary(string='Total Financing Requirement', currency_field='currency_id',compute="_compute_total_financing_requirement",store=True)
    
    budget_content = fields.Html(string='Supplimentary Statements', sanitize=False, translate=True)
    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    total_amount_financed = fields.Monetary(string='Total Amount Financed', currency_field='currency_id', compute='_compute_total_amount_financed', store=True)
    financing_difference = fields.Monetary(string='Difference', currency_field='currency_id', compute='_compute_financing_difference', store=True)
    approved_contigency_recovery = fields.Monetary(string="Approved Contigency Recovery",currency_field="currency_id")
    approved_additional_budget_t1 = fields.Monetary(string="Approved Supplimentary (Tier1)",currency_field="currency_id")
    adjustment_t1_id = fields.Many2one("budget.adjustment.t1",string="Budget Adjustment",readonly=True,copy=False,)
    adjustment_t1_count = fields.Integer(compute="_compute_adjustment_t1_count")
    
    adjustment_request_line_groups_json = fields.Char(
        compute="_compute_adjustment_request_line_groups_json"
    )
    request_line_row_col_count = fields.Integer(
        compute="_compute_request_line_row_col_count"
    )

    _REQUEST_LINE_COLS = [
        "contingency",
        "undistributed_budget",
        "approved_additional_budget",
    ]


    def _six_month_error(self):
        self.ensure_one()
        if self.env['ir.config_parameter'].sudo().get_param(
            'tbip_budget_control.enforce_supplimentary_six_month'
        ) != 'True':
            return False
        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            return False
        cutoff = fy.date_from + relativedelta(months=6)
        if fields.Date.context_today(self) < cutoff:
            return _(
                "Supplementary Budget can be created for fiscal year %(fy)s only from "
                "%(date)s (6 months after the fiscal year starts).",
                fy=fy.display_name,
                date=cutoff.strftime('%d/%m/%Y'),
            )
        return False

    @api.constrains('fiscal_year_id')
    def _check_fiscal_year_six_months(self):
        for rec in self:
            msg = rec._six_month_error()
            if msg:
                raise ValidationError(msg)

   

    @api.depends()
    def _compute_adjustment_request_line_groups_json(self):
        groups = json.dumps([
            {
                "label": "Budget Request Granted",
                "columns": self._REQUEST_LINE_COLS,
            }
        ])

        for rec in self:
            rec.adjustment_request_line_groups_json = groups

    @api.depends()
    def _compute_request_line_row_col_count(self):
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        visible_segments = 0
        for i in range(1, 11):
            plan = self.env["account.analytic.plan"].search(
                [("segments", "=", f"segment{i}")],
                limit=1,
            )
            if plan and plan in company_allowed_plans:
                visible_segments += 1

        for rec in self:
            # segment columns
            # + distributed_budget
            # + allocated_budget
            # + additional_budget_requested
            rec.request_line_row_col_count = 2 + visible_segments + 3
            
    @api.depends("adjustment_t1_id")
    def _compute_adjustment_t1_count(self):
        for rec in self:
            rec.adjustment_t1_count = 1 if rec.adjustment_t1_id else 0 
            
    # @api.depends('fiscal_year_id')
    # def _compute_special_balances(self):
    #     MoveLine = self.env['account.move.line']
    #
    #     for rec in self:
    #         rec.contigency_balance = 0.0
    #         rec.undistributed_balance = 0.0
    #
    #         if not rec.fiscal_year_id:
    #             continue
    #
    #         date_from = rec.fiscal_year_id.date_from
    #         date_to = rec.fiscal_year_id.date_to
    #
    #         contingency_accounts = self.env['account.account'].search([
    #             ('is_contingency', '=', True)
    #         ])
    #
    #         undistributed_accounts = self.env['account.account'].search([
    #             ('is_surrender', '=', True)
    #         ])
    #
    #         rec.contigency_balance = sum(
    #             MoveLine.search([
    #                 ('account_id', 'in', contingency_accounts.ids),
    #                 ('parent_state', '=', 'posted'),
    #                 ('date', '>=', date_from),
    #                 ('date', '<=', date_to),
    #             ]).mapped(lambda l: l.debit - l.credit)
    #         )
    #
    #         rec.undistributed_balance = sum(
    #             MoveLine.search([
    #                 ('account_id', 'in', undistributed_accounts.ids),
    #                 ('parent_state', '=', 'posted'),
    #                 ('date', '>=', date_from),
    #                 ('date', '<=', date_to),
    #             ]).mapped(lambda l: l.debit - l.credit)
    #         )
    
    @api.depends('fiscal_year_id')
    def _compute_special_balances(self):
        FundLine = self.env['budget.fund.line']
    
        for rec in self:
            rec.contigency_balance = 0.0
            rec.undistributed_balance = 0.0
    
            if not rec.fiscal_year_id:
                continue
    
            contingency_lines = FundLine.search([
                ('fund_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('fund_type', '=', 'contingency'),
            ])
    
            undistributed_lines = FundLine.search([
                ('fund_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('fund_type', '=', 'surrender'),
            ])
    
            rec.contigency_balance = sum(contingency_lines.mapped('balance'))
            rec.undistributed_balance = sum(undistributed_lines.mapped('balance'))    
    
    @api.depends('fiscal_year_id')
    def _compute_available_to_t1_ids(self):
        Request = self.env['budget.adjustment.t1.request']
    
        for rec in self:
            requests = Request.search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('state', 'in', ['pending_approval', 'approved']),
                ('clearance_status', 'in', ['open','partial']),
            ])
    
            rec.available_to_t1_ids = requests.mapped('segment1')
            
            
    @api.depends("fiscal_year_id", "contigency_balance")
    def _compute_advanced_contigency(self):
        BudgetPlanning = self.env["budget.planning"]
    
        for rec in self:
            rec.advanced_contigency = 0.0
    
            if not rec.fiscal_year_id:
                continue
    
            planning = BudgetPlanning.search([
                ("fiscal_year_id", "=", rec.fiscal_year_id.id),
                ("budget_category", "=" , 'general_budget')
            ], limit=1)
    
            if planning:
                rec.advanced_contigency = (
                    planning.contingency_amount - rec.contigency_balance
                )
        
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        for view_type in ('form', 'list'):
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue

            line_segment1_nodes = set()
            if view_type == 'form':
                line_segment1_nodes = (
                    set(arch.xpath(
                        "//field[@name='supplimentary_t1_ids']//field[@name='segment1']"
                    ))
                    |
                    set(arch.xpath(
                        "//field[@name='finance_line_ids']//field[@name='segment1']"
                    ))
                )

            company_allowed_plans = self.env.company.allowed_analytic_plan_ids
            user = self.env.user

            for node in arch.xpath("//field"):
                field_name = node.get('name')
                if not field_name or not field_name.startswith('segment'):
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1,
                )

                if not plan or plan not in company_allowed_plans:
                    node.set('column_invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set('string', plan.name or field_name.capitalize())

                # Line-level segment1: scope to header Tier1(To) + descendants
                if view_type == 'form' and node in line_segment1_nodes:
                    node.set(
                        'domain',
                        "[('id','child_of',parent.to_t1),"
                        "('block_entries','=',False)]",
                    )
                    continue

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field,
                    self.env['account.analytic.account'],
                )

                if allowed_values:
                    node.set(
                        'domain',
                        f"[('id','child_of',{allowed_values.ids}),"
                        f"('block_entries','=',False)]",
                    )
                else:
                    node.set(
                        'domain',
                        f"[('plan_id','=',{plan.id}),"
                        f"('block_entries','=',False)]",
                    )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'budget.supplimentary') or 'New'
        records = super().create(vals_list)
        return records
    
    
    def action_fetch_from_tier1_request(self):
        if self.state == 'approved':
            raise ValidationError(_(
                "You cannot load lines once the Supplementary record has been approved."
            ))
    
        self.supplimentary_t1_ids = [(5, 0, 0)]
    
        vals_list = []
    
        T1Request = self.env["budget.adjustment.t1.request"]   
    
        for t1 in self.to_t1:
            requests = T1Request.search([
                ("fiscal_year_id", "=", self.fiscal_year_id.id),
                ("segment1", "=", t1.id),
                ("state", "=", 'approved')
            ])
    
            for request in requests:
                for line in request.adjustment_request_line_ids.filtered(
                    lambda l: l.balance_granted > 0
                ):
                    vals_list.append((0, 0, {
                        "segment1": line.segment1.id,
                        "segment2": line.segment2.id,
                        "segment3": line.segment3.id,
                        "segment4": line.segment4.id,
                        "segment5": line.segment5.id,
                        "segment6": line.segment6.id,
                        "segment7": line.segment7.id,
                        "segment8": line.segment8.id,
                        "segment9": line.segment9.id,
                        "segment10": line.segment10.id,
                        "account_id": line.with_context(
                            show_parent_account=True
                        ).sudo().account_id.id,
                        "distributed_budget": line.distributed_budget,
                        "allocated_budget": line.allocated_budget,
                        "additional_budget_requested": line.additional_budget_requested,
                        "budget_adjustment_t1_request_id": request.id,
                        "budget_adjustment_t1_request_line_id": line.id,
                        "contingency": line.contingency,
                        "undistributed_budget": line.undistributed_budget,
                        "approved_additional_budget": line.approved_additional_budget,
                    }))
    
        self.supplimentary_t1_ids = vals_list
        
        
    
    @api.depends('name')
    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.supplimentary'
            
    
    def action_load_accounts(self):
        for record in self:
    
            all_parent_accounts = self.env['account.account'].with_context(
            show_parent_account=True
            ).sudo().search([])
    
            def collect_accounts(accounts):
                """
                Recursively collect accounts to load.
                - If an account has show_in_re = True -> include it, stop going deeper.
                - If an account has show_in_re = False -> skip it, recurse into its children.
                - If an account has no children and show_in_re = False -> don't include it.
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
    
            budget_category = 'general_budget'
            budget_types = self.env['budget.type'].search(
            [('show_in', '=', budget_category)]
            ).sorted(key=lambda bt: bt.sequence or 0)
    
            # Only consider budget types whose ceiling type is one of:
            # Tax, Non-Tax, Centrally Managed Revenue.
            allowed_ceiling_types = ('tax', 'non_tax', 'centrally_managed')
            budget_types = budget_types.filtered(
            lambda bt: any(
                ct.type in allowed_ceiling_types
                for ct in bt.budget_ceiling_type_ids
            )
            )
    
            lines = []
    
            for btype in budget_types:
                allowed_groups = btype.account_chapter_ids.ids
        
                filtered_accounts = accounts_to_load.filtered(
                    lambda acc: acc.account_chapter_id.id in allowed_groups
                )
        
                for acc in filtered_accounts:
                    lines.append((0, 0, {
                        'account_id': acc.id,
                        'account_chapter_id': acc.chapter_group_id.id,
                        'account_sub_chapter_id': acc.account_chapter_id.id,
                        'budget_type_id': btype.id,
                    }))
    
            record.finance_line_ids = [(5, 0, 0)] + lines
            
    
    @api.depends("supplimentary_t1_ids.from_supplimentary")
    def _compute_financed_by_supplimentary(self):
        for rec in self:
            rec.financed_by_supplimentary = sum(
                rec.supplimentary_t1_ids.mapped("from_supplimentary")
            )
            
    
    @api.depends("advanced_contigency", "financed_by_supplimentary")
    def _compute_total_financing_requirement(self):
        for rec in self:
            rec.total_financing_requirement = (
                rec.advanced_contigency + rec.financed_by_supplimentary
            )
            
    
    
 
    @api.depends('finance_line_ids.amt_current')
    def _compute_total_amount_financed(self):
        for rec in self:
            rec.total_amount_financed = sum(
                rec.finance_line_ids.mapped('amt_current')
            )
 
    @api.depends('total_financing_requirement', 'total_amount_financed')
    def _compute_financing_difference(self):
        for rec in self:
            rec.financing_difference = rec.total_financing_requirement - rec.total_amount_financed
 
    
    @api.constrains('total_amount_financed', 'total_financing_requirement')
    def _check_total_amount_financed(self):

        for rec in self:

            if float_compare(

                rec.total_amount_financed,

                rec.total_financing_requirement,

                precision_rounding=rec.currency_id.rounding or 0.01,

            ) > 0:

                raise ValidationError(_(

                    "Total Amount Financed (%(financed)s) cannot exceed "

                    "Total Financing Requirement (%(required)s).",

                    financed=rec.total_amount_financed,

                    required=rec.total_financing_requirement,

                ))
                
    
    @api.constrains(
    "approved_additional_budget_t1",
    "supplimentary_t1_ids",
    "supplimentary_t1_ids.additional_budget_granted",
    )
    def _check_additional_budget_granted(self):
        for rec in self:
            total_granted = sum(
                rec.supplimentary_t1_ids.mapped("additional_budget_granted")
            )
    
            if total_granted > rec.approved_additional_budget_t1:
                raise ValidationError(_(
                    "The Total Additional Budget Granted(%.2f) cannot exceed the "
                    "Approved Additional Budget Tier1 (%.2f)."
                ) % (
                    total_granted,
                    rec.approved_additional_budget_t1,
                ))
                
    
    @api.constrains(
        "approved_contigency_recovery",
        "approved_additional_budget_t1",
        "finance_line_ids.amt_current",
    )
    def _check_amt_current(self):
        for rec in self:
            available_amount = (
                rec.approved_contigency_recovery
                + rec.approved_additional_budget_t1
            )
 
            # skip until the approved amounts are entered
            if float_is_zero(available_amount, precision_rounding=rec.currency_id.rounding):
                continue
 
            total_amt_current = sum(rec.finance_line_ids.mapped("amt_current"))
 
            if float_compare(
                total_amt_current,
                available_amount,
                precision_rounding=rec.currency_id.rounding,
            ) > 0:
                raise ValidationError(_(
                    "The Total Amount Financed (%.2f) cannot exceed the available amount (%.2f), "
                    "which is the sum of Approved Contingency Recovery and Approved Additional Budget T1."
                ) % (total_amt_current, available_amount))
                
    
    # def write(self, vals):
    #     res = super().write(vals)
    #
    #     if vals.get("state") == "approved":
    #         self._create_budget_adjustment_t1()
    #
    #     return res
                
    
    def _create_budget_adjustment_t1(self):
        self.ensure_one()
    
        lines = self.supplimentary_t1_ids.filtered(
            lambda l: l.additional_budget_granted > 0
        )
    
        if not lines:
            raise ValidationError(_(
                "No Additional Budget Granted values found in Lines!"
            ))
    
        adjustment_lines = []
    
        for line in lines:
            adjustment_lines.append((0, 0, {
                "segment1": line.segment1.id,
                "segment2": line.segment2.id,
                "segment3": line.segment3.id,
                "segment4": line.segment4.id,
                "segment5": line.segment5.id,
                "segment6": line.segment6.id,
                "segment7": line.segment7.id,
                "segment8": line.segment8.id,
                "segment9": line.segment9.id,
                "segment10": line.segment10.id,    
                "account_id": line.with_context(show_parent_account=True).sudo().account_id.id,    
                "distributed_budget": line.distributed_budget,
                "allocated_budget": line.allocated_budget,
                "additional_budget_requested": line.additional_budget_requested,   
                "approved_additional_financing": line.additional_budget_granted,
                "surrendered_budget": ((line.undistributed_budget or 0.0)+ (line.from_undistributed or 0.0)),
                "budget_supplimentary_id": self.id,
                "budget_adjustment_t1_request_id": line.budget_adjustment_t1_request_id.id,
                "budget_adjustment_t1_request_line_id": line.budget_adjustment_t1_request_line_id.id,
            }))
    
        adjustment = self.env["budget.adjustment.t1"].create({
            "fiscal_year_id": self.fiscal_year_id.id,
            "to_t1": [(6, 0, self.to_t1.ids)],
            "to_line_ids": adjustment_lines,
            "state":"draft"   
        })
        
        self.adjustment_t1_id = adjustment
        adjustment.request_validation()
        
 
            
        reviews = adjustment.review_ids.filtered(lambda r: r.status == "pending")
        if reviews:
            reviews.sudo().write({"reviewer_ids": [(6, 0, self.env.user.ids)]})
            adjustment.invalidate_recordset()
            adjustment._validate_tier(reviews)
        adjustment._apply_granted_to_request_lines()
 
    def action_view_budget_adjustment(self):
        self.ensure_one()
    
        if not self.adjustment_t1_id:
            return False
    
        return {
            "type": "ir.actions.act_window",
            "name": _("Budget Adjustment T1"),
            "res_model": "budget.adjustment.t1",
            "view_mode": "form",
            "res_id": self.adjustment_t1_id.id,
            "target": "current",
        }
                
    
    
    
    
    
    
class BudgetSupplimentaryLine(models.Model):
    _name = 'budget.supplimentary.t1.line'
    _description = 'Budget Supplimentary T1 Line'

    supplimentary_id = fields.Many2one(
        'budget.supplimentary', string='Supplimentary', required=True,
        ondelete='cascade', index=True)
    
    currency_id = fields.Many2one(
        'res.currency', related='supplimentary_id.currency_id', store=True,
        readonly=True)

    
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one(
        'account.analytic.account', string='Segment 10')

    account_id = fields.Many2one("account.account",string="Account",context={'show_parent_account': True})

    distributed_budget = fields.Monetary(string='Distributed Budget', currency_field='currency_id')
    allocated_budget = fields.Monetary(string='Allocated Budget', currency_field='currency_id') 
    additional_budget_requested = fields.Monetary(string='Additional Budget Requested',currency_field='currency_id')   
    contingency = fields.Monetary(string='Contingency', currency_field='currency_id')
    undistributed_budget = fields.Monetary(string='Undistributed Budget', currency_field='currency_id')   
    approved_additional_budget=fields.Monetary(string='Approved Additional Budget',currency_field='currency_id')
    balance_on_budget_request = fields.Monetary(string='Balance on Budget Request',currency_field='currency_id',compute="_compute_balance_on_budget_request",store=True)    
    from_undistributed = fields.Monetary(string='From Undistributed', currency_field='currency_id')     
    from_supplimentary = fields.Monetary(string='Supplimentary Requested', currency_field='currency_id',compute="_compute_from_supplimentary",store=True)     
    additional_budget_granted=fields.Monetary(string='Supplimentary Granted', currency_field='currency_id')     
    budget_adjustment_t1_request_line_id = fields.Many2one('budget.adjustment.t1.request.line',string='Request Line')    
    budget_adjustment_t1_request_id=fields.Many2one('budget.adjustment.t1.request',string="Request")
    request_status=fields.Selection(related="budget_adjustment_t1_request_id.state",string="Request Status")
    
    
    
    # @api.depends(
    # "from_supplimentary",
    # "supplimentary_id.approved_additional_budget_t1",
    # "supplimentary_id.supplimentary_t1_ids.from_supplimentary",
    # )
    # def _compute_additional_budget_granted(self):
    #     for line in self:
    #         parent = line.supplimentary_id
    #
    #         total = sum(
    #             parent.supplimentary_t1_ids.mapped("from_supplimentary")
    #         )
    #
    #         if not line.from_supplimentary or not total:
    #             line.additional_budget_granted = 0.0
    #             continue
    #
    #         line.additional_budget_granted = (
    #             line.from_supplimentary
    #             / total
    #             * parent.approved_additional_budget_t1
    #         )
    
    
    @api.onchange(
    "from_supplimentary",
    "supplimentary_id.approved_additional_budget_t1",
    )
    def _onchange_additional_budget_granted(self):
        parent = self.supplimentary_id
    
        total = sum(parent.supplimentary_t1_ids.mapped("from_supplimentary"))
    
        if not total:
            self.additional_budget_granted = 0.0
        elif self.from_supplimentary:
            self.additional_budget_granted = (
                self.from_supplimentary
                / total
                * parent.approved_additional_budget_t1
            )
    
    @api.depends('additional_budget_requested', 'contingency', 'undistributed_budget', 'approved_additional_budget')
    def _compute_balance_on_budget_request(self):
        for rec in self:
            rec.balance_on_budget_request = (
                (rec.additional_budget_requested or 0.0)
                - (rec.contingency or 0.0)
                - (rec.undistributed_budget or 0.0)
                - (rec.approved_additional_budget or 0.0)
            )
            
    @api.depends("balance_on_budget_request", "from_undistributed")
    def _compute_from_supplimentary(self):
        for rec in self:
            rec.from_supplimentary = (
                rec.balance_on_budget_request - rec.from_undistributed
            )
            
    
    
    
class BudgetSupplimentaryFinanceLine(models.Model):
    _name = 'budget.supplimentary.finance.line'
    _description = 'Budget Supplimentary FInance Line'
    
    company_id = fields.Many2one("res.company",related="supplimentary_id.company_id")
    currency_id = fields.Many2one('res.currency', related='supplimentary_id.currency_id', store=True,readonly=True)
    supplimentary_id = fields.Many2one('budget.supplimentary', string='Supplimentary', required=True,ondelete='cascade', index=True)   
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')
    budget_type_id=fields.Many2one('budget.type',string="Budget Type")
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_id = fields.Many2one(
        "account.account",
        string="Account",
    context={'show_parent_account': True})
    
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    remarks=fields.Char(string="Remarks")
    
    amt_current = fields.Monetary(string="FY",currency_field='currency_id')
    label_current = fields.Char(compute='_compute_fy_labels', store=False)
    
    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)]
            rec.account_chapter_domain = json.dumps(domain)
    
    @api.depends('supplimentary_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.supplimentary_id.fiscal_year_id
            year = None
            if fy:               
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year          
            rec.label_current = f"Amount {year}"  if year else "Amount FY"
            
            
    
            


    