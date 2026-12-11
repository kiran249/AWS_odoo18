from odoo import fields, models


class SubStatus(models.Model):
    _inherit = 'sub.status'

    # 'Closed' is added here rather than in tbip_base so the base list of sub
    # statuses stays untouched. ondelete must be 'cascade': status_type is
    # required, and Odoo refuses a selection_add value that falls back to
    # 'set null' on a required field.
    status_type = fields.Selection(
        selection_add=[('closed', 'Closed')],
        ondelete={'closed': 'cascade'},
    )
