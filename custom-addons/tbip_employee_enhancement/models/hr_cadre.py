from odoo import fields, models

class HrCadre(models.Model):
    _name = 'hr.cadre'
    _description = 'Cadre Master'
    _rec_name = 'name'

    code = fields.Char(required=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('cadre_code_unique',
         'unique(code)',
         'Cadre code must be unique.')
    ]