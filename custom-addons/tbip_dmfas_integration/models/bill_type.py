from odoo import api, models,fields,_

class BillType(models.Model):
    _inherit = "bill.type"

    bill_type = fields.Selection([
        ('advance_bill', 'Advance Bill'),
        ('contract_advance_bill', 'Vendor Advance Bill'),
        ('contract_bill', 'Vendor Bill'),
        ('payroll_bill', 'Salary Bill '),
        ('pension_bill', 'Pension Bill '),
        ('off_budget_bill', 'Off Budget Bill '),
        ('contingent_liability_bill', 'Contingent Liability Bill '),
        ('debt_repayment','Debt Repayment'),
    ], string="Bill Type", required=True)   