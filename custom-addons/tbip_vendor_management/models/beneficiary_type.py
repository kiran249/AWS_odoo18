from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class BeneficiaryType(models.Model):
    _name = 'beneficiary.type'
    _description = 'Beneficiary Type'
    _rec_name = 'display_name'
    _order = 'sequence, beneficiary_type'

    beneficiary_type = fields.Selection([
        ('employee', 'Employee'),       
        ('contractor', 'Contractor'),
        ('pensioner', 'Pensioner'),
       
    ], string="Beneficiary Type", required=True)

    code = fields.Char(
        string="Code",
        required=True,
        copy=False,
    )

    description = fields.Text(
        string="Description"
    )
    name = fields.Char(string='Name',translate=True)
    sequence = fields.Integer(
        string="Sequence",
        default=1
    )

    active = fields.Boolean(
        string="Active",
        default=True
    )

    display_name = fields.Char(
        string="Display Name",
        compute='_compute_display_name',
        store=True
    )

    _sql_constraints = [
        (
            'code_unique',
            'unique(code)',
            'The code must be unique.'
        ),
        (
            'beneficiary_type_unique',
            'unique(beneficiary_type)',
            'This beneficiary type already exists.'
        ),
    ]

    @api.depends('code', 'name', 'beneficiary_type')
    def _compute_display_name(self):
        selection = dict(
            self._fields['beneficiary_type']._description_selection(self.env)
        )
        for rec in self:
            label = rec.name or selection.get(rec.beneficiary_type, '')
            rec.display_name = f"[{rec.code}] {label}" if rec.code else label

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

    # def name_get(self):
    #     result = []

    #     selection_dict = dict(
    #         self._fields['beneficiary_type'].selection
    #     )

    #     for rec in self:
    #         beneficiary_name = selection_dict.get(
    #             rec.beneficiary_type,
    #             ''
    #         )

    #         label = (
    #             f"[{rec.code}] {beneficiary_name}"
    #             if rec.code
    #             else beneficiary_name
    #         )

    #         result.append((rec.id, label))

    #     return result

                