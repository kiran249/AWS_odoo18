from odoo import models, fields

class SubStatus(models.Model):
    _inherit = "sub.status"

    
    status_type = fields.Selection(
        selection_add=[
            ('waiting', 'In Queue'),
            ('categorized', 'Categorized'),
            ('rejected', 'Rejected'),
        ],
        ondelete={
            'waiting': 'set default',
            'categorized':'set default',
            'rejected':'set default',
        },
        default='',
    )