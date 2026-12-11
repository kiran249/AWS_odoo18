from odoo import models, fields


class AssetAsset(models.Model):
    _inherit = 'asset.asset'

    acquisition_request_id = fields.Many2one(
        'asset.acquisition.request', string='Acquisition Request',
        copy=False, readonly=True,
    )
    source = fields.Selection(
        [
            ('manual', 'Manual'),
            ('contract', 'Contract'),
            ('purchase_order', 'Purchase Order'),
            ('project', 'Project'),
            ('state_system', 'State Asset System'),
        ],
        string='Source', readonly=True,
        help='Origin of this asset, carried from the acquisition request.',
    )
    acquisition_method_id = fields.Many2one(
        'acquisition.method', string='Acquisition Method', readonly=True,
        help='Acquisition method, carried from the acquisition request.',
    )

    is_manual_registry = fields.Boolean(
        string='Manually Registered', copy=False, readonly=True,
        help='Set when the asset is created directly from the Asset '
             'Registry, not through an acquisition request, project or '
             'receipt.',
    )

    