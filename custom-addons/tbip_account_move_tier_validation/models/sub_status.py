from odoo import models, fields


class SubStatus(models.Model):
    _inherit = "sub.status"

    
    status_type = fields.Selection(
        selection_add=[
            ('ready_to_process', 'Ready'),
        ],
        ondelete={
            'ready_to_process': 'set default'
        },
        default='',
    )

