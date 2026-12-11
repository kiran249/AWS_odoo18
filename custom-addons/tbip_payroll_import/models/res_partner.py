from odoo import fields, models,api,_


class ResPartner(models.Model):
    _inherit = "res.partner"

   
    is_common = fields.Boolean(
        string="Common"
    )
    is_tax_authority = fields.Boolean(
        string="Tax Authority"
    )

    is_sso = fields.Boolean(
        string="SSO"
    )

    enable_payroll_operations = fields.Boolean(
        compute="_compute_enable_payroll_operations"
    )

    @api.depends_context("company")
    def _compute_enable_payroll_operations(self):
        enabled = self.env.company.enable_payroll_operations
        for rec in self:
            rec.enable_payroll_operations = enabled