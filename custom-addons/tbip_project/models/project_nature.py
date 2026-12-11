# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectNature(models.Model):
    _name = 'project.nature'
    _description = 'Project Nature'
    _order = 'code'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(
        string='Code',
        required=True,
        size=1,
        help='Single character code used in Project Code generation (e.g. A, B, 1, 2)'
    )
    active = fields.Boolean(default=True)

    type = fields.Selection(
        selection=[
            ('capital', 'Capital'),
                ('non_capital', 'Non-Capital'),
                ('hybrid', 'Hybrid'),
                ('other', 'Other')
        ], String="Type", required=True
    )

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Project Nature code must be unique!'),
    ]

    @api.constrains('code')
    def _check_code_length(self):
        for rec in self:
            if rec.code and len(rec.code) != 1:
                raise ValidationError(_('Project Nature code must be exactly 1 character.'))

    @api.depends('name', 'code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code}]   {rec.name}"
