from odoo import fields, models


class RevenueType(models.Model):
    _name = "revenue.type"
    _description = "Revenue Type"
    _order = "code, name"

    name = fields.Char(
        string="Revenue Type",
        required=True,
    )

    code = fields.Char(
        string="Code",
        required=True,
    )

    revenue_account_id = fields.Many2one(
        "account.account",
        string="Revenue Account",
        required=True,
        domain="[('deprecated', '=', False)]",
    )


    description = fields.Text(
        string="Description",translate=True,
    )

    _sql_constraints = [
        (
            "revenue_type_code_unique",
            "unique(code)",
            "Revenue Type Code must be unique.",
        ),
    ]