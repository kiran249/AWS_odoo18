from odoo import fields, models, api, _
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    enable_smart_cash = fields.Boolean(
        string="Smart Cash",
        default=False,
    )

    smart_cash_receivable_account_id = fields.Many2one(
        'account.account',
        string="Smart Cash Receivable Account",
        check_company=True,
    )


