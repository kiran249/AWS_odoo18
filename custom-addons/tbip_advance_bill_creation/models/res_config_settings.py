from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    advance_account_id = fields.Many2one(
        related="company_id.advance_account_id",
        readonly=False,
        string="Advance Control Account",
    )
    advance_product_id = fields.Many2one(
        related="company_id.advance_product_id",
        readonly=False,
        string="Advance Deduction Product",
    )

    enable_bill_tax_control = fields.Boolean(
        related="company_id.enable_bill_tax_control",
        readonly=False,
    )

    bill_tax_product_id = fields.Many2one(
        related="company_id.bill_tax_product_id",
        readonly=False,
        domain="[('bill_tax', '=', True)]",
    )

    # bill_tax_liability_account_id = fields.Many2one(
    #     related="company_id.bill_tax_liability_account_id",
    #     readonly=False,
    #     domain="[('account_type', '=', 'liability_current')]",
    # )
