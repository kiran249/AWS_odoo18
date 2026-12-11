
from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    user_delegation_id = fields.Many2one(
        "user.delegation",
        string="user Delegation",
        ondelete="cascade",
    )
