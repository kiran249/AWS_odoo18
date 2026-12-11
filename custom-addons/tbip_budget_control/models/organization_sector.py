from odoo import models, fields

class OrganizationSector(models.Model):
    _name = 'organization.sector'
    _description = 'Organization Sector'

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True, translate=True)
    