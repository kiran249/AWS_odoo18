from odoo import fields, models, api

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    purchase_tolerance_limit = fields.Float(
        string="Purchase Tolerance Limit (%)",
        config_parameter='tbip_purchase_extension.purchase_tolerance_limit'
    )

    enable_tolerance_justification = fields.Boolean(
        compute="_compute_enable_tolerance_justification"
    )

    draft_reference_type = fields.Char(
        string="Draft Reference Type",
        config_parameter='tbip_purchase_extension.draft_reference_type',
        default='RFQ'
    )

    final_reference_type = fields.Char(
        string="Final Reference Type",
        config_parameter='tbip_purchase_extension.final_reference_type',
        default='PO'
    )
    company_currency_id = fields.Many2one(
    related="company_id.currency_id",
    readonly=True,
    )
    threshold_limit = fields.Float(
        string="Encumbrance / Commitment Threshold",
        config_parameter='tbip_purchase_extension.threshold_limit'
    )



    @api.depends("purchase_tolerance_limit")
    def _compute_enable_tolerance_justification(self):
        for rec in self:
            rec.enable_tolerance_justification = rec.purchase_tolerance_limit > 10