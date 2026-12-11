from odoo import fields, models

class TierDefinition(models.Model):
    _inherit = "tier.definition"

    has_hold = fields.Boolean(
        string="Allow Hold",
        default=False,
        help="Allow option to hold a record.",
    )

    hold_button_label = fields.Char(string="Hold Label",translate=True)