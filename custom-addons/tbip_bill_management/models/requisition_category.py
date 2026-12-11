from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class RequisitionCategory(models.Model):
    _name = 'requisition.category'
    _description = 'Requisition Category'
    _rec_name = 'display_name'
    _order = 'code'

    code = fields.Char(
        string="Code",
        required=True,
        copy=False,
    )

    requisition_category = fields.Selection([
        ('search_rescue', 'Search and Rescue Operations'),
        ('relief_measures', 'Relief Measures'),
        ('clearance_affected', 'Clearance of Affected Areas'),
        ('purchase_rice', 'Purchase of Rice'),
        ('purchase_fuel', 'Purchase of Fuel'),
        ('agriculture', 'Agriculture Related'),
        ('animal_husbandry', 'Animal Husbandry Related'),
        ('fishery', 'Fishery Related'),
        ('housing', 'Housing'),
        ('infrastructure', 'Infrastructure'),
        ('capacity_building', 'Capacity Building'),
        ('other', 'Other'),
    ], string="Requisition Category", required=True)

    display_name = fields.Char(
        compute='_compute_display_name',
        store=True
    )
    active = fields.Boolean(
        string="Active",
        default=True
    )

    _sql_constraints = [
        (
            'code_unique',
            'unique(code)',
            'The code must be unique.'
        ),
        (
            'requisition_category_unique',
            'unique(requisition_category)',
            'This requisition category already exists.'
        ),
    ]

    @api.depends('code', 'requisition_category')
    def _compute_display_name(self):
        selection_dict = dict(
            self._fields['requisition_category'].selection
        )

        for rec in self:
            category_name = selection_dict.get(
                rec.requisition_category,
                ''
            )

            rec.display_name = (
                f"[{rec.code}] {category_name}"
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