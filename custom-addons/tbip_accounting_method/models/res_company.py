from odoo import fields, models

class ResCompany(models.Model):
    _inherit = 'res.company'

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

    # accounting_method = fields.Selection(
    #     [
    #         ("accrual_basis", "Accrual Basis"),
    #         ("cash_basis", "Cash Basis"),
    #         ("modified_cash", "Modified Cash"),
    #         ("modified_accrual", "Modified Accrual")
    #     ],
    #     default="accrual_basis",
    #     string="Accounting Method",
    #     help="Defines the accounting basis used by this company."
    # )