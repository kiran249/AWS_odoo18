from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    payroll_tax_revenue_account_id = fields.Many2one(
        "account.account",
        string="Tax Revenue Account",
        related="company_id.payroll_tax_revenue_account_id",
        readonly=False,
        check_company=True,
    )