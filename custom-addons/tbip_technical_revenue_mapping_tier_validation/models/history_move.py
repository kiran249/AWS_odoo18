from odoo import api, fields, models, _


class HistoryMove(models.Model):
    _inherit = "history.move"

    organization_account_mapping_id = fields.Many2one(
        "organization.account.mapping",
        string="Technical Revenue Mapping",
        ondelete="cascade",
    )