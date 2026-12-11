from odoo import models, fields


class SubStatus(models.Model):
    _inherit = "sub.status"

    
    status_type = fields.Selection(
        selection_add=[
            ('pending', 'Pending'),
            ('on_hold', 'On Hold'),
        ],
        ondelete={
            'pending': 'set default',
            'on_hold': 'set default',
        },
        default='',
    )

