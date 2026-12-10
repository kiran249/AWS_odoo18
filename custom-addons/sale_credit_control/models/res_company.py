from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    credit_block_overdue = fields.Boolean(
        string="Block Customers with Overdue Invoices",
        default=True,
    )
    credit_overdue_grace_days = fields.Integer(
        string="Overdue Grace Days",
        default=0,
        help="Invoices are only considered overdue this many days after their due date.",
    )
    credit_include_open_orders = fields.Boolean(
        string="Count Uninvoiced Sales Orders in Exposure",
        default=True,
        help="Confirmed sales orders that are not invoiced yet are added to the "
             "customer's credit exposure.",
    )
    credit_warning_threshold = fields.Float(
        string="Credit Warning Threshold (%)",
        default=80.0,
        help="Show a warning on quotations when the customer has used this "
             "percentage of their credit limit.",
    )
