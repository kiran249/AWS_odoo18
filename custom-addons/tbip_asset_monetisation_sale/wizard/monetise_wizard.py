from odoo import fields, models, _


class MonetiseWizard(models.TransientModel):
    _name = 'asset.monetise.wizard'
    _description = 'Monetise Asset Wizard'

    asset_id = fields.Many2one(
        'asset.asset', string='Asset', required=True, readonly=True)
    monetisation_type = fields.Selection(
        [('sale', 'Sale'), ('rental', 'Rental'), ('lease', 'Lease')],
        string='Monetisation Type', required=True, default='sale')

    def action_confirm(self):
        self.ensure_one()
        # The combo-blocking rules are enforced in _open_monetisation_order
        # (via _check_can_monetise), which raises a clear message when the
        # chosen type is not allowed for the asset's current state.
        return self.asset_id._open_monetisation_order(self.monetisation_type)
