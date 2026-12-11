from odoo import models, fields, api, _
from lxml import etree
import json

class ResCompany(models.Model):
    _inherit = 'res.company'
    
    allowed_analytic_plan_ids = fields.Many2many(
        'account.analytic.plan',
        'company_allowed_analytic_plan_rel',
        'company_id',
        'plan_id',
        string="Active Segments",
    )

    exempted_org = fields.Many2many(
        'account.analytic.account',
        string='Exempted Organisations',
    )

    segment1_domain = fields.Char(
        compute="_compute_segment1_domain",
        string="Segment1 Domain",
        store=False
    )
    enable_budget_control = fields.Boolean(string="Enable Budget Control")
    enable_approval_workflow = fields.Boolean(string="Enable Approval Workflow")
    enable_cash_plan_control = fields.Boolean(string="Enable Cash Plan Control")
    enable_payroll_operations = fields.Boolean(string="Enable Payroll Control")
    
    enable_purchase = fields.Boolean(string="Enable Purchase")
    control_level = fields.Selection(
        [
            ('group', 'Group'),
            ('sub_group', 'Sub Group'),
            ('account', 'Account'),
        ],
        string='Control Level')
    
    
    interim_payable_account_id = fields.Many2one(
        'account.account',
        string='Interim Payable Account',
        domain=[('account_type', '=', 'liability_payable')]
    )

    interim_receivable_account_id = fields.Many2one(
        'account.account',
        string='Interim Receivable Account',
        domain=[('account_type', '=', 'asset_receivable')]
    )
    interim_income_account_id = fields.Many2one(
        'account.account',
        string='Interim Income Account',
        domain=[('account_type', '=', 'income')],
    )
    payroll_net_salary_payable_account_id = fields.Many2one(
        'account.account',
        string='Net Salary Payable Account'
    )

    payroll_tax_liability_account_id = fields.Many2one(
        'account.account',
        string='Tax Liability Account'
    )

    payroll_employee_contribution_account_id = fields.Many2one(
        'account.account',
        string='Employee Contribution Account'
    )

    payroll_employer_contribution_account_id = fields.Many2one(
        'account.account',
        string='Employer Contribution Account'
    )
    accounting_method = fields.Selection(
        [
            ("accrual_basis", "Accrual Basis"),
            ("cash_basis", "Cash Basis"),
            ("modified_cash", "Modified Cash"),
            ("modified_accrual", "Modified Accrual")
        ],
        default="accrual_basis",
        string="Accounting Method",
        help="Defines the accounting basis used by this company."
    )

    
    @api.depends('allowed_analytic_plan_ids')
    def _compute_segment1_domain(self):
        for rec in self:
            company = rec.env.company
            user = rec.env.user

            plan = rec.env['account.analytic.plan'].search([('segments', '=', 'segment1')], limit=1)

            if not plan:
                rec.segment1_domain = "[]"
                continue

            allowed_values = getattr(user, "allowed_segment1_ids", rec.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                rec.segment1_domain = (
                    "[('id','child_of', %s), ('block_entries','=', False)]" % allowed_ids
                )
            else:
                rec.segment1_domain = (
                    "[('plan_id','=', %s), ('block_entries','=', False)]" % plan.id
                )

    def write(self, vals):
        res = super().write(vals)
        # Check if allowed plans were changed
        if 'allowed_analytic_plan_ids' in vals:
            for company in self:
                users = self.env['res.users'].search([('company_id', '=', company.id)])
                users._clear_invalid_segments()  
        return res
    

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
            arch = etree.fromstring(arch_str.encode("utf-8"))
        except Exception:
            return res

        company = self.env.company
        
        new_label = "Exempted Organizations"

        for node in arch.xpath("//field[@name='exempted_org']"):
            node.set("string", new_label)
            modifiers = json.loads(node.get("modifiers") or "{}")
            modifiers["string"] = new_label

            node.set("modifiers", json.dumps(modifiers))
        form_meta["arch"] = etree.tostring(arch, encoding="unicode")
        return res