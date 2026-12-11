from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    is_consolidated_fund = fields.Boolean(
        string='Is Consolidated Fund',
        default=False,
        tracking=True,
        help="Tick if this Funding Source segment is the Consolidated Fund. "
             "While processing a Payment Order, payments charged to this funding "
             "source are checked against the Cash Release Plan / Weekly Cash Limit "
             "and against the bank balance within the TSA (Treasury Single Account).",
    )

    is_earmarked_fund = fields.Boolean(
        string='Is Earmarked / Extra-Budgetary Fund',
        default=False,
        tracking=True,
        help="Tick if this Funding Source segment is an Earmarked Fund or an "
             "Extra-Budgetary Fund. While processing a Payment Order, payments "
             "charged to this funding source are checked against the bank balance "
             "of the bank account attached to this specific fund.",
    )

    source_of_fund = fields.Boolean(
        related="plan_id.source_of_fund",
        readonly=True,
    )

    @api.constrains('is_consolidated_fund', 'is_earmarked_fund')
    def _check_fund_type(self):
        for account in self:
            if account.is_consolidated_fund and account.is_earmarked_fund:
                raise ValidationError(_(
                    "Funding source '%s' cannot be both a Consolidated Fund and an "
                    "Earmarked / Extra-Budgetary Fund.", account.display_name))
            
    @api.onchange('plan_id')
    def _onchange_plan_id_clear_fund_type(self):
        if not self.source_of_fund:
            self.is_consolidated_fund = False
            self.is_earmarked_fund = False