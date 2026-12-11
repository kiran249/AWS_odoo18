from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_pension = fields.Boolean(string="Pension")
    is_contingent = fields.Boolean(
        string="Contingent"
    )
    payroll_component = fields.Selection([
        ('gross_salary', 'Gross Salary'),
        ('employer_expense', 'Employer Contribution Expense'),
        ('tax_liability', 'Tax Liability'),
        ('employee_contribution', 'Employee Contribution'),
        ('employer_contribution', 'Employer Contribution'),
    ], string="Payroll Component")