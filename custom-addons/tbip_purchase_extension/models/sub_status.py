from odoo import models, fields


class SubStatus(models.Model):
    _inherit = "sub.status"

    status_type = fields.Selection(
        selection_add=[
            ('request_cancel', 'Request for Cancellation'),
            ('request_terminate', 'Request for Termination'),
            ('terminate', 'Terminate'),
        ],
        ondelete={
            'request_cancel': 'set default',
            'request_terminate': 'set default',
            'terminate': 'set default',
        },
    )