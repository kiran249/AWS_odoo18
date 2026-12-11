from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    advance_account_id = fields.Many2one(
        "account.account",
        string="Advance Control Account",
        domain="[('company_id', '=', id)]",
        help="Account posted against when advance deduction lines are added to bills.",
    )
    advance_product_id = fields.Many2one(
        "product.product",
        string="Advance Deduction Product",
        domain="[('type', '=', 'service')]",
        help="Service product used on bill lines to trigger advance deduction. "
             "Selecting this product auto-fills the partner's advance amount.",
    )

    enable_bill_tax_control = fields.Boolean(
        string="Enable Vendor Bill Tax Control",
        help="Enable separate tax voucher creation for vendor bills.",
    )

    bill_tax_product_id = fields.Many2one(
        comodel_name="product.product",
        string="Bill Tax Product",
        domain="[('bill_tax', '=', True)]",
        help="Product used for the tax line in vendor bill tax vouchers.",
    )

    # bill_tax_liability_account_id = fields.Many2one(
    #     comodel_name="account.account",
    #     string="Bill Tax Liability Account",
    #     domain="[('account_type', '=', 'liability_current')]",
    #     check_company=True,
    #     help="Liability account used for vendor bill tax vouchers.",
    # )