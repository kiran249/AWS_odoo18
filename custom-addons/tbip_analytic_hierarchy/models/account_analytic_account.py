from odoo import fields, models


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    # The base ``color`` field on account.analytic.account is defined as a
    # related field (and therefore read-only). We redefine it here as a plain
    # stored Integer so users can assign colors directly on the analytic
    # account, which is used to style the nodes in the hierarchy view.
    color = fields.Integer(
        string="Color",
        readonly=False,
        related=None
    )
