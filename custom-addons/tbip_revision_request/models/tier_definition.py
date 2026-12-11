from odoo import api, fields, models


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    allow_revision_request = fields.Boolean(
        string="Allow Revision Request",
        default=False,
        help="If enabled, users can raise a revision request against records "
             "under this tier definition.",
    )

    auto_create_revision_on_approval = fields.Boolean(
        string="Auto Create Revision on Approval",
        compute="_compute_auto_create_revision_on_approval",
        store=True,
        readonly=True,
    )

    @api.depends("allow_revision_request")
    def _compute_auto_create_revision_on_approval(self):
        for record in self:
            if record.auto_create_revision_on_approval:
                record.auto_create_revision_on_approval = record.allow_revision_request

                