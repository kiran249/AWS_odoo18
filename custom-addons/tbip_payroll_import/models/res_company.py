from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    payroll_tax_revenue_account_id = fields.Many2one(
        "account.account",
        string="Tax Revenue Account",
        domain="[('deprecated', '=', False)]",
        check_company=True,
    )