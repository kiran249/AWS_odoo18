from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class InvestmentType(models.Model):
    _name = 'investment.type'
    _description = 'Investment Type'
    _rec_name = 'name'
    _order = 'name'

    name = fields.Char(
        string='Investment Type',
        required=True,
        tracking=True,
    )

    type = fields.Selection(
        [
            ('shares', 'Shares'),
            ('bond', 'Bond'),
            ('gold', 'Gold'),
            ('others', 'Others'),
        ],
        string='Type',
        required=True,
    )

    account_id = fields.Many2one(
        'account.account',
        string='Chart of Account',
        required=True,
    )

    @api.constrains('type')
    def _check_unique_type(self):
        for record in self:
            if record.type:
                duplicate = self.search([
                    ('type', '=', record.type),
                    ('id', '!=', record.id),
                ], limit=1)

                if duplicate:
                    raise ValidationError(
                        _("An investment type with this type already exists.")
                    )

    @api.constrains('name')
    def _check_unique_name(self):
        for record in self:
            if record.name:
                duplicate = self.search([
                    ('name', '=ilike', record.name.strip()),
                    ('id', '!=', record.id),
                ], limit=1)

                if duplicate:
                    raise ValidationError(
                        _("Investment type name must be unique.")
                    )