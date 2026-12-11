from odoo import api, fields, models, _

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    enable_smart_cash = fields.Boolean(
        string="Smart Cash",
        related='company_id.enable_smart_cash',
        readonly=False,
    )

    smart_cash_receivable_account_id = fields.Many2one(
        'account.account',
        string="Smart Cash Receivable Account",
        related='company_id.smart_cash_receivable_account_id',
        readonly=False,
        check_company=True,
    )