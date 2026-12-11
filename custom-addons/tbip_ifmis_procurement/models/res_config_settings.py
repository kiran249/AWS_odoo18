from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    restrict_duplicate_organization = fields.Boolean(
        string="Restrict Duplicate Organization",
        config_parameter="tbip_ifmis_procurement.restrict_duplicate_organization",
        help="If enabled, only one Procurement Plan can be created per Organization."
    )
    allow_current_year_planning = fields.Boolean(
        string="Allow Current-Year Planning Calendar",
        config_parameter="tbip_ifmis_procurement.allow_current_year_planning",
        help="If enabled, a Planning Calendar may have its dates inside the fiscal "
             "year it plans for (on or before the fiscal year end), so a plan can "
             "still be prepared for the current year. Normally all dates must be "
             "before the fiscal year starts."
    )