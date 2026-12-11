from odoo import models, fields


class DebtTemplate(models.Model):
    _name = 'debt.template'
    _description = 'Debt Templates'

    name = fields.Char(required=True)

    template_type = fields.Selection([
        ('lender', 'Lender/Granter'),
        ('schedule', 'Debt Service Schedule'),
        ('disbursement', 'Disbursement Schedule'),
        ('payment_request', 'Payment Request'),
        ('deposit', 'Deposit Confirmation'),
    ], required=True)

    version = fields.Char(default='1.0')

    active = fields.Boolean(default=True)

    template_file = fields.Binary(
        string='Template File',
        required=True
    )

    template_file_name = fields.Char(
        required=True
    )