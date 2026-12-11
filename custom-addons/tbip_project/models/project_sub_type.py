# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectSubType(models.Model):
    _name = 'project.sub.type'
    _description = 'Project Sub-Type'
    _order = 'code'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(
        string='Code',
        required=True,
        size=2,
        help='Two character code used in Project Code generation (e.g. AA, B1, 01)'
    )
    active = fields.Boolean(default=True)

    type = fields.Selection([
        ('roads', 'Roads'),
        ('bridges', 'Bridges'),
        ('irrigation_system', 'Irrigation System'),
        ('energy_distribution','Energy Distribution')
        ], string='Type', required=True)

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Project Sub-Type code must be unique!'),
    ]

    @api.constrains('code')
    def _check_code_length(self):
        for rec in self:
            if rec.code and len(rec.code) != 2:
                raise ValidationError(_('Project Sub-Type code must be exactly 2 characters.'))

    @api.depends('name', 'code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code}]   {rec.name}"
