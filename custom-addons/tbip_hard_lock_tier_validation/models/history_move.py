from odoo import fields, models


class HistoryMove(models.Model):
    _inherit = "history.move"

    hard_lock_id = fields.Many2one(
        "account.hard.lock", string="Hard Lock", ondelete="cascade"
    )
