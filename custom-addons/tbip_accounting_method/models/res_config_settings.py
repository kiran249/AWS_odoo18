from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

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