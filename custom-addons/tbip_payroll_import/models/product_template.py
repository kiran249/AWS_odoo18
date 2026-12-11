from odoo import fields, models,api,_


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_net_salary_payable = fields.Boolean(
        string="Net Salary Payable"
    )

    enable_payroll_operations = fields.Boolean(
        compute="_compute_enable_payroll_operations"
    )
    payroll_component = fields.Selection(
    selection_add=[('loan_repayment', 'Loan Repayment')],
    ondelete={'loan_repayment': 'set null'})

    @api.depends_context("company")
    def _compute_enable_payroll_operations(self):
        enabled = self.env.company.enable_payroll_operations
        for rec in self:
            rec.enable_payroll_operations = enabled