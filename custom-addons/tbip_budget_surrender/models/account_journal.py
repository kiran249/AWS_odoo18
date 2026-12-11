from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    is_surrender = fields.Boolean(
        string='Is Undistributed',
    )
