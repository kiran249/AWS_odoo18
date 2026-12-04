from odoo import fields, models


class DummyTest(models.Model):
    _name = 'dummy.test'
    _description = 'Dummy Test Record'
    _order = 'id desc'

    name = fields.Char(string='Name', required=True)
    description = fields.Text(string='Description')
    active = fields.Boolean(default=True)
