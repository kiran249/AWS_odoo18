from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    is_contingency = fields.Boolean(
        string='Contingency Journal'
    )

    is_emergency = fields.Boolean(
        string='Emergency Journal'
    )
