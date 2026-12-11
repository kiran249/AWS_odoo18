from odoo import fields, models,api,_
from odoo.exceptions import ValidationError


class AccountAccount(models.Model):
    _inherit = "account.account"

    is_inter_government_transfer_account = fields.Boolean(
        string="Inter-Government Transfer Account",
        help="Used as the intermediate clearing account for "
             "inter-government transfers.",
    )

    @api.constrains('is_inter_government_transfer_account')
    def _check_inter_government_transfer_account(self):
        for record in self:
            if not record.is_inter_government_transfer_account:
                continue

            existing_account = self.search(
                [
                    (
                        'is_inter_government_transfer_account',
                        '=',
                        True,
                    ),
                    (
                        'id',
                        '!=',
                        record.id,
                    ),
                ],
                limit=1,
            )

            if existing_account:
                raise ValidationError(
                    _(
                        "Only one account can be configured as "
                        "'Inter-Government Transfer Account'.\n\n"
                        "The account '%s' is already configured."
                    )
                    % existing_account.display_name
                )

    