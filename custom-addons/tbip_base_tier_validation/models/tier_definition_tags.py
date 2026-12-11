from odoo import models, fields
from random import randint

class TierDefinitionTags(models.Model):
    _name = 'tier.definition.tags'
    _description = 'Tier Definition Tags'
    _order = 'name'

    def _get_default_color(self):
        return randint(1, 11)

    name = fields.Char(string="Name", required=True)
    color = fields.Integer(string='Color Index', default=_get_default_color)