from odoo import models, fields, api, _
from odoo.exceptions import UserError,ValidationError

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    enable_budget_control = fields.Boolean(
        string="Enable Budget Control",
        related="company_id.enable_budget_control",
        readonly=False,
        config_parameter='tbip_base.enable_budget_control',
    )

    enable_approval_workflow = fields.Boolean(
        string="Enable Approval Workflow",
        related="company_id.enable_approval_workflow",
        readonly=False,
        # config_parameter='tbip_base.enable_approval_workflow',
    )

    enable_cash_plan_control = fields.Boolean(
        string="Enable Cash Plan Control",
        related="company_id.enable_cash_plan_control",
        readonly=False,
        config_parameter='tbip_base.enable_cash_plan_control',
    )
    # control_level = fields.Selection(
    #     [
    #         ('group', 'Group'),
    #         ('sub_group', 'Sub Group'),
    #         ('account', 'Account'),
    #     ],
    #     string='Control Level',config_parameter='tbip_base.control_level',
    #     default='group',related="company_id.control_level",readonly=False)

    control_level = fields.Selection(
        related="company_id.control_level",
        string="Control Level",
        readonly=False
    )

    enable_cash_basis = fields.Boolean(
        string="Enable Cash Basis Accounting",
        help="Install TBIP Cash Basis Accounting module"
    )
    
    enable_payroll_operations = fields.Boolean(
        related='company_id.enable_payroll_operations',
        readonly=False
    )
    
    #new fields   
    interim_payable_account_id = fields.Many2one(
        'account.account',
        string='Interim Payable Account',
        domain=[('account_type', '=', 'liability_payable'),('system_defined','=',True)],
        related='company_id.interim_payable_account_id',
        readonly=False
    )

    interim_receivable_account_id = fields.Many2one(
        'account.account',
        string='Interim Receivable Account',
        domain=[('account_type', '=', 'asset_receivable'),('system_defined','=',True)],
        related='company_id.interim_receivable_account_id',
        readonly=False
    )

    interim_income_account_id = fields.Many2one(
        'account.account',
        string='Interim Income Account',
        domain=[('account_type', '=', 'income'),('system_defined','=',True)],
        related='company_id.interim_income_account_id',
        readonly=False
    )

    account_cash_basis_base_account_id = fields.Many2one(
        comodel_name='account.account',
        string="Interim Expense Account",
        readonly=False,
        check_company=True,
        related='company_id.account_cash_basis_base_account_id',
        domain=[('deprecated', '=', False),('account_type', '=', 'expense'),('system_defined','=',True)])
    
    payroll_net_salary_payable_account_id = fields.Many2one(
        'account.account',
        related='company_id.payroll_net_salary_payable_account_id',
        readonly=False,
        domain="[('account_type', '=', 'liability_current')]",
    )

    payroll_tax_liability_account_id = fields.Many2one(
        'account.account',
        related='company_id.payroll_tax_liability_account_id',
        readonly=False,
        domain="[('account_type', '=', 'liability_current')]",
    )

    payroll_employee_contribution_account_id = fields.Many2one(
        'account.account',
        related='company_id.payroll_employee_contribution_account_id',
        readonly=False,
        domain="[('account_type', '=', 'liability_current')]",
    )

    payroll_employer_contribution_account_id = fields.Many2one(
        'account.account',
        related='company_id.payroll_employer_contribution_account_id',
        readonly=False,
        domain="[('account_type', '=', 'liability_current')]",
    )

    accounting_method = fields.Selection(
        # [("accrual_basis", "Accrual Basis"),
        # ("cash_basis", "Cash Basis"),
        # ("modified_cash", "Modified Cash"),
        # ("modified_accrual", "Modified Accrual")
        # ],
        string="Accounting Method",
        related="company_id.accounting_method",
        required=True,
        readonly=False
    )
    
    payment_allocation_crde = fields.Boolean(string="Credit/Debit Payment Allocation")
    enable_journal_voucher=fields.Boolean(string="Enable Journal Voucher")
    enable_financial_reports=fields.Boolean(string="Enable Financial Reports")
    enable_purchase=fields.Boolean(string="Enable Purchase",related="company_id.enable_purchase",readonly=False)

    enable_user_name_visible = fields.Boolean(
        string="Enable User Full Name in Menu",
        config_parameter='tbip_base.enable_user_name_visible'
    )

    enable_duplicate_autocomplete = fields.Boolean(
        string="Enable Duplicate Autocomplete",
        help="Show matching existing records as suggestions when typing name "
             "fields (partners, employees, products, etc.). Helps prevent "
             "creation of duplicate records. Installs tbip_duplicate_autocomplete.",
    )
    
    


    @api.onchange('accounting_method')
    def _onchange_accounting_method(self):
        if self.accounting_method:
            if self.accounting_method != 'accrual_basis':
                self.tax_exigibility = True
            else:
                self.tax_exigibility = False
                self.interim_payable_account_id = False
                self.interim_receivable_account_id = False
                self.interim_income_account_id = False
                self.account_cash_basis_base_account_id = False
                self.tax_cash_basis_journal_id = False
            
            taxes = self.env['account.tax'].search([('company_id', '=', self.company_id.id)])
            
            for tax in taxes:
                if self.accounting_method == 'accrual_basis':
                    tax.tax_exigibility = 'on_invoice'
                    
                elif self.accounting_method == 'cash_basis':
                    tax.tax_exigibility = 'on_payment'
                    
                elif self.accounting_method == 'modified_cash':
                    if tax.type_tax_use == 'purchase':
                        tax.tax_exigibility = 'on_payment'
                    else:
                        tax.tax_exigibility = 'on_invoice'
                        
                elif self.accounting_method == 'modified_accrual':
                    if tax.type_tax_use == 'purchase':
                        tax.tax_exigibility = 'on_invoice'
                    else:
                        tax.tax_exigibility = 'on_payment'


    @api.constrains(
        'accounting_method',
        'tax_exigibility',
        'interim_receivable_account_id',
        'interim_payable_account_id',
        'account_cash_basis_base_account_id',
        'tax_cash_basis_journal_id',
        'interim_income_account_id'
    )
    def _check_cash_basis_requirements(self):
        for rec in self:
            if rec.accounting_method == 'cash_basis':
                required_fields = {
                    'tax_exigibility': "Cash Basis",
                    'interim_receivable_account_id': "Interim Receivable Account",
                    'interim_payable_account_id': "Interim Payable Account",
                    'account_cash_basis_base_account_id': "Interim Expense Account",
                    'interim_income_account_id': "Interim Income Account",
                    'tax_cash_basis_journal_id': "Tax Cash Basis Journal",
                }
                missing = [label for field, label in required_fields.items() if not rec[field]]
                if missing:
                    raise ValidationError(
                            f"Please configure cash basis journals and accounts. Missing: {', '.join(missing)}"
                        )
            elif rec.accounting_method == 'modified_cash':
                required_fields = {
                    'tax_exigibility': "Cash Basis",
                    'interim_payable_account_id': "Interim Payable Account",
                    'account_cash_basis_base_account_id': "Interim Expense Account",
                    'tax_cash_basis_journal_id': "Tax Cash Basis Journal",
                }
                missing = [label for field, label in required_fields.items() if not rec[field]]
                if missing:
                    raise ValidationError(
                            f"Please configure cash basis journals and accounts. Missing: {', '.join(missing)}"
                        )
            elif rec.accounting_method == 'modified_accrual':
                required_fields = {
                    'tax_exigibility': "Cash Basis",
                    'interim_receivable_account_id': "Interim Receivable Account",
                    'interim_income_account_id': "Interim Income Account",
                    'tax_cash_basis_journal_id': "Tax Cash Basis Journal",
                }
                missing = [label for field, label in required_fields.items() if not rec[field]]
                if missing:
                    raise ValidationError(
                            f"Please configure cash basis journals and accounts. Missing: {', '.join(missing)}"
                        )
                    
                    
    
    @api.constrains('enable_budget_control', 'control_level')
    def _check_budget_control_requirements(self):
        for config in self:
            if not config.enable_budget_control:
                continue  
            
            if not config.control_level:
                raise ValidationError(_("Please select a Control Level before enabling Budget Control."))
    
    
            accounts = self.env['account.account'].sudo().search([
                ('company_ids', 'in', config.company_id.id),    
                ('account_type', 'in', ['income', 'expense']),
                ('system_defined', '=', False),
            ])
    
            if not accounts:
                continue  
    
            missing_accounts = []
            if config.control_level == 'group':
                missing_accounts = accounts.filtered(lambda a: not a.chapter_group_id)
    
            elif config.control_level == 'sub_group':
                missing_accounts = accounts.filtered(lambda a: not a.account_chapter_id)
    
            elif config.control_level == 'account':
                missing_accounts = accounts.filtered(lambda a: not a.chapter_group_id or not a.account_chapter_id)
    
    
    
            if missing_accounts:
                raise ValidationError(_("Some income or expense accounts are missing the required group or sub-group configuration for the selected control level. Please update them before enabling budget control."))

    
    
    

    
    
    
    @api.model
    def get_values(self):
        res = super().get_values()
        
        

        res['enable_cash_basis'] = self._is_module_installed(
            'tbip_accounting_method'
        )
        
        res['enable_budget_control'] = (
            self.env.company.enable_budget_control
            and self._is_module_installed('tbip_budget_control')
            and self._is_module_installed('tbip_budget_tier_validation')
            and self._is_module_installed('tbip_budget_plan')
            and self._is_module_installed('tbip_budget_plan_tier_validation')
            and self._is_module_installed('tbip_budget_planning_tier_validation')
            and self._is_module_installed('tbip_budget_preparation_tier_validation')
        )

        # res['enable_cash_plan_control'] = (self.env.company.enable_cash_plan_control and self._is_module_installed('tbip_cash_release_plan')
        #     and self._is_module_installed('tbip_cash_release_plan_tier_validation'))
        
        res['payment_allocation_crde'] = self._is_module_installed(
            'tbip_payment_allocation'
        )
        res['enable_payroll_operations'] = (self.env.company.enable_payroll_operations and self._is_module_installed('tbip_payroll_import')
            and self._is_module_installed('tbip_payroll_import_tier_validation'))
        
        res['enable_journal_voucher'] = self._is_module_installed(
            'tbip_journal_voucher'
        )
        res['enable_financial_reports'] = self._is_module_installed(
            'tbip_financial_reports'
        )
        res['enable_purchase'] = (self.env.company.enable_purchase and self._is_module_installed('tbip_purchase_extension')
            and self._is_module_installed('tbip_purchase_tier_validation'))
        
        
        res['enable_approval_workflow'] = (
            self.env.company.enable_approval_workflow and
            self._is_module_installed('tbip_base_tier_validation')
            and self._is_module_installed('tbip_base_tier_validation_forward')
            and self._is_module_installed('tbip_base_tier_validation_return')
            and self._is_module_installed('tbip_account_move_tier_validation')
            and self._is_module_installed('tbip_account_payment_tier_validation')
            and self._is_module_installed('tbip_base_tier_validation_server_action')
            and self._is_module_installed('tbip_tier_validation_history')
            and self._is_module_installed('tbip_user_tier_validation')
            and self._is_module_installed('tbip_partner_tier_validation')
            and self._is_module_installed('tbip_user_delegation')
            and self._is_module_installed('tbip_tier_validation_escalation')
            and self._is_module_installed('tbip_base_tier_validation_correction')
            and self._is_module_installed('tbip_base_tier_validation_extension')   )

        res['enable_duplicate_autocomplete'] = self._is_module_installed(
            'tbip_duplicate_autocomplete'
        )

        company = self.env.company
        if company.accounting_method != 'accrual_basis':
            self._handle_module(True, 'tbip_accounting_method')
            res['enable_cash_basis'] = True
        


        return res

    
    def set_values(self):
        super().set_values()
        
        self._handle_module(
            self.enable_cash_basis,
            'tbip_accounting_method'
        )
        self._handle_module(
            self.enable_budget_control,
            'tbip_budget_control'
        )
        self._handle_module(
            self.enable_budget_control,
            'tbip_budget_tier_validation'
        )
        self._handle_module(
            self.enable_budget_control,
            'tbip_budget_plan'
        )
        self._handle_module(
            self.enable_budget_control,
            'tbip_budget_plan_tier_validation'
        )
        self._handle_module(
            self.enable_budget_control,
            'tbip_budget_planning_tier_validation'
        )
        self._handle_module(
            self.enable_budget_control,
            'tbip_budget_preparation_tier_validation'
        )
        # self._handle_module(
        #     self.enable_cash_plan_control,
        #     'tbip_cash_release_plan'
        # )
        # self._handle_module(
        #     self.enable_cash_plan_control,
        #     'tbip_cash_release_plan_tier_validation'
        # )
        self._handle_module(
            self.enable_payroll_operations,
            'tbip_payroll_import'
        )
        self._handle_module(
            self.enable_payroll_operations,
            'tbip_payroll_import_tier_validation'
        )

        
        self._handle_module(
            self.payment_allocation_crde,
            'tbip_payment_allocation'
        )
        
        self._handle_module(
            self.enable_journal_voucher,
            'tbip_journal_voucher'
        )
        
        self._handle_module(
            self.enable_financial_reports,
            'tbip_financial_reports'
        )
        self._handle_module(
            self.enable_purchase,
            'tbip_purchase_extension'
        )
        self._handle_module(
            self.enable_purchase,
            'tbip_purchase_tier_validation'
        )
        
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_base_tier_validation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_base_tier_validation_forward'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_base_tier_validation_server_action'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_base_tier_validation_return'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_account_move_tier_validation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_account_payment_tier_validation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_tier_validation_history'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_user_tier_validation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_partner_tier_validation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_user_delegation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_tier_validation_escalation'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_base_tier_validation_correction'
        )
        self._handle_module(
            self.enable_approval_workflow,
            'tbip_base_tier_validation_extension'
        )

        self._handle_module(
            self.enable_user_name_visible,
            'tbip_web_user_menu_visible'
        )
        
        
        self._handle_module(
            self.enable_duplicate_autocomplete,
            'tbip_duplicate_autocomplete'
        )
        
        
        
        
        

   
    def _is_module_installed(self, module_name):
        module = self.env['ir.module.module'].search(
            [('name', '=', module_name)]
        )
        return module.state == 'installed'


    def _handle_module(self, enable, module_name):
        module = self.env['ir.module.module'].search(
            [('name', '=', module_name)]
        )

        if enable and module.state != 'installed':
            module.button_immediate_install()

        # if not enable and module.state == 'installed':
        #     module.button_immediate_uninstall()
