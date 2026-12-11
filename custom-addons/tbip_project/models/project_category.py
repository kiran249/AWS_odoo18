# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectCategory(models.Model):
    _name = 'project.category'
    _description = 'Project Category'
    _order = 'code'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(
        string='Code',
        required=True,
        size=1,
        help='Single character code used in Project Code generation (e.g. A, B, 1, 2)'
    )
    active = fields.Boolean(default=True)

    # Repair and Maintenance are one category (code 4). 'repair' stays only so
    # older records keep a valid value; new records use 'maintenance'.
    type = fields.Selection([
        ('new', 'New Asset / Scheme'),
        ('extension', 'Extension'),
        ('expansion', 'Expansion'),
        ('maintenance', 'Repair / Maintenance'),
        ('ongoing', 'Ongoing / Migrated'),
        ('repair', 'Repair (old)'),
    ], string="Type", required=True,)

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Project Category code must be unique!'),
    ]

    @api.constrains('code')
    def _check_code_length(self):
        for rec in self:
            if rec.code and len(rec.code) != 1:
                raise ValidationError(_('Project Category code must be exactly 1 character.'))

    @api.depends('name', 'code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code}]   {rec.name}"
