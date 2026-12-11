from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class RefundType(models.Model):
    _name = 'refund.type'
    _description = 'Refund Type'
    _rec_name = 'display_name'
    _order = 'code'

    code = fields.Char(
        string="Code",
        required=True,
        copy=False,
    )

    refund_type = fields.Selection([
        ('overpayment', 'Overpayment'),
        ('deposit', 'Deposit Refund'),
        ('court', 'Court Ordered'),
        ('tax', 'Tax Refund'),
    ], string="Refund Type", required=True)

    display_name = fields.Char(
        compute='_compute_display_name',
        store=True
    )

    active = fields.Boolean(
        default=True
    )

    _sql_constraints = [
        (
            'code_unique',
            'unique(code)',
            'The code must be unique.'
        ),
        (
            'refund_type_unique',
            'unique(refund_type)',
            'This refund type already exists.'
        ),
    ]

    @api.depends('code', 'refund_type')
    def _compute_display_name(self):
        selection_dict = dict(
            self._fields['refund_type'].selection
        )

        for rec in self:
            refund_name = selection_dict.get(
                rec.refund_type,
                ''
            )

            rec.display_name = (
                f"[{rec.code}] {refund_name}"
            )

    @api.constrains('code')
    def _check_code_format(self):
        for rec in self:
            if rec.code and not rec.code.isalnum():
                raise ValidationError(_(
                    "Only alphanumeric characters are allowed in code."
                ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code'):
                vals['code'] = vals['code'].upper()

        return super().create(vals_list)

    def write(self, vals):
        if vals.get('code'):
            vals['code'] = vals['code'].upper()

        return super().write(vals)