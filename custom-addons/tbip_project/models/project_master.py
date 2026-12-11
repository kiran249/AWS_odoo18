from odoo import models, fields, api


class ProjectSubtype(models.Model):
    _name = 'project.subtype'
    _description = 'Project Sub-Type'
    _order = 'project_type_output, name'

    name = fields.Char(string='Sub-Type Name', required=True, translate=True)
    project_type_output = fields.Selection([
        ('infrastructure', 'Infrastructure'),
        ('goods_supply', 'Goods & Supply'),
        ('other', 'Other'),
    ], string='Project Type Output', required=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('name_type_unique', 'unique(name, project_type_output)',
         'Sub-Type name must be unique per Project Type Output.'),
    ]


class ProjectBeneficiary(models.Model):
    _name = 'project.beneficiary'
    _description = 'Project Beneficiary'
    _order = 'name'

    name = fields.Char(string='Beneficiary', required=True, translate=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('name_unique', 'unique(name)', 'Beneficiary name must be unique.'),
    ]
