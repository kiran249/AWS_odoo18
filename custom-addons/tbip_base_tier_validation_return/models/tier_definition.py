# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    has_return = fields.Boolean(
        string="Allow Return",
        default=False,
        help="Allow option to 'Return' to different person.",
    )

    return_button_label = fields.Char(string="Return Label",translate=True)