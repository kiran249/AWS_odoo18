from odoo import api, fields, models, _


class PublicDepositType(models.Model):
    _name = "public.deposit.type"
    _description = "Public Deposit Type"

    name = fields.Char(required=True)
    code = fields.Char()
    debit_account_id = fields.Many2one("account.account", required=True)
    credit_account_id = fields.Many2one("account.account", required=True)
    revenue_account_id = fields.Many2one("account.account")
    