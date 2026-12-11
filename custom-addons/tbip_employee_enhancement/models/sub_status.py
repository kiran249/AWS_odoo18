from odoo import models, fields


class SubStatus(models.Model):
    _inherit = "sub.status"

    
    status_type = fields.Selection(
        selection_add=[
            ('retired', 'Retired'),
        ],
        ondelete={
            'retired': 'set default'
        },
        default='',
    )
