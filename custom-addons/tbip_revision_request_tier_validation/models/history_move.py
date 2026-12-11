from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    revision_request_id = fields.Many2one(
        'revision.request', string="Revision Request"
    )
