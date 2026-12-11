from odoo import fields, models

class HrGrade(models.Model):
    _name = 'hr.grade'
    _description = 'Grade Master'
    _rec_name = 'name'

    

    code = fields.Char(required=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('grade_code_unique',
         'unique(code)',
         'Grade code must be unique.')
    ]