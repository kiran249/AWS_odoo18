from odoo import fields, models , api,_
from odoo.exceptions import ValidationError


class AccountAccount(models.Model):
    _inherit = 'account.account'

    is_central = fields.Boolean(
        string='Is Central',
        default=False,
    )

    @api.constrains('is_central', 'company_ids')
    def _check_single_central_account(self):
        for account in self:
            if not account.is_central:
                continue

            existing_central = self.search([
                ('id', '!=', account.id),
                ('is_central', '=', True),
                ('company_ids', 'in', account.company_ids.ids),
            ], limit=1)

            if existing_central:
                raise ValidationError(
                    _(
                        "Only one Central Account is allowed for a company.\n\n"
                        "Company: %s\n"
                        "Central Account already configured: %s"
                    )
                    % (
                        account.company_ids.display_name,
                        existing_central.display_name,
                    )
                )