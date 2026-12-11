from odoo import fields, models,api,_
from odoo . exceptions import ValidationError,UserError

class AccountJournal(models.Model):
    _inherit = "account.journal"

    payment_mode_id = fields.Many2one("account.payment.mode",string="Payment Mode")
    allowed_payment_mode_ids= fields.Many2many("account.payment.mode",string="Allowed Payment Modes")

    def _get_default_account_domain(self):
        base_domain = super()._get_default_account_domain()

        return f"""({base_domain}) + (
            [('is_central', '=', True)]
            if is_treasury
            else []
        )"""

    default_account_id = fields.Many2one(
            comodel_name='account.account',
            check_company=True,
            copy=False,
            ondelete='restrict',
            string='Default Account',
            domain=_get_default_account_domain,
        )

    @api.constrains('is_treasury', 'company_id')
    def _check_single_treasury_journal(self):
        for journal in self:
            if not journal.is_treasury:
                continue

            existing_treasury = self.search([
                ('id', '!=', journal.id),
                ('is_treasury', '=', True),
                ('company_id', '=', journal.company_id.id),
            ], limit=1)

            if existing_treasury:
                raise ValidationError(
                    _(
                        "Only one Central Treasury Journal is allowed per company.\n\n"
                        "Company: %s\n"
                        "Central Treasury Journal already configured: %s"
                    )
                    % (
                        journal.company_id.display_name,
                        existing_treasury.display_name,
                    )
                )