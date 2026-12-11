# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectTypeOutput(models.Model):
    _name = 'project.type.output'
    _description = 'Type of Project'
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
        ('infrastructure', 'Infrastructure'),
        ('buildings', 'Buildings & Structures'),
        ('plant_equipment', 'Plant & Equipment'),
        ('ict', 'ICT Systems'),
        ('land', 'Land & Improvements'),
        ('goods_supply', 'Goods & Supplies'),
        ('service_delivery', 'Service Delivery Programme'),
        ('capacity_building', 'Capacity Building & Training'),
        ('project_management', 'Project Management'),
        ('social_protection', 'Social Protection & Welfare'),
        ('other', 'Other'),
    ], string='Type', required=True)
    # A Capital project picks only Capital types, a Non-Capital project only
    # Non-Capital types; Hybrid and Other projects pick any type. Left empty,
    # the type is offered to Hybrid and Other projects only.
    nature_type = fields.Selection([
        ('capital', 'Capital'),
        ('non_capital', 'Non-Capital'),
    ], string='For Nature',
        help='Capital types are offered to Capital projects, Non-Capital types '
             'to Non-Capital projects. Hybrid and Other projects can use any type.')

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Type of Project code must be unique!'),
    ]

    @api.constrains('code')
    def _check_code_length(self):
        for rec in self:
            if rec.code and len(rec.code) != 2:
                raise ValidationError(_('Type of Project code must be exactly 2 characters.'))

    @api.depends('name', 'code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code}]   {rec.name}"
