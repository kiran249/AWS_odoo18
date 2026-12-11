from odoo import _, api, fields, models


class AssetAsset(models.Model):
    _inherit = 'asset.asset'

    # ------------------------------------------------------------------
    # Reverse link from the asset back to its source project.
    # Populated by _prepare_asset_vals when auto-creation fires on
    # project approval. Read-only and non-copyable so the audit
    # trail between the project and the asset stays intact.
    # ------------------------------------------------------------------
    source_project_id = fields.Many2one(
        'project.project',
        string='Source Project',
        readonly=True,
        copy=False,
        index=True,
        ondelete='set null',
        help='Capital project that produced this asset via the '
             'auto-create-on-approval flow.',
    )
    # Stored related char so the project code is visible in list
    # views, searchable, and available on exports without needing
    # to join through source_project_id every time.
    project_reference = fields.Char(
        related='source_project_id.project_code',
        string='Project Reference',
        store=True,
        readonly=True,
    )

    # ------------------------------------------------------------------
    # Reverse link from maintenance / repair projects that attached
    # to this asset via project.project.linked_asset_id. The asset
    # itself is not modified when a maintenance project links to
    # it - this is a display-only relation surfaced via a smart
    # button.
    # ------------------------------------------------------------------
    linked_maintenance_project_ids = fields.One2many(
        'project.project',
        'linked_asset_id',
        string='Maintenance / Repair Projects',
        help='Projects categorised as maintenance or repair that '
             'reference this asset via their parent-project chain. '
             'Populated by the project side; no data is written to '
             'the asset when a project links here.',
    )
    linked_maintenance_project_count = fields.Integer(
        compute='_compute_linked_maintenance_project_count',
        string='Maintenance Projects',
    )

    maintenance_cost = fields.Monetary(
        string='Repair / Maintenance Cost',
        compute='_compute_maintenance_cost',
        store=True,
        currency_field='currency_id',
        help='Total payments_made across all projects (maintenance, '
             'repair, extension, expansion) currently linked to this '
             'asset. Auto-updates when payments reconcile on any '
             'linked project.',
    )

    @api.depends(
        'linked_maintenance_project_ids',
        'linked_maintenance_project_ids.payments_made',
    )
    def _compute_maintenance_cost(self):
        for asset in self:
            asset.maintenance_cost = sum(
                (p.payments_made or 0.0)
                for p in asset.linked_maintenance_project_ids
            )

    @api.depends('linked_maintenance_project_ids')
    def _compute_linked_maintenance_project_count(self):
        for asset in self:
            asset.linked_maintenance_project_count = len(
                asset.linked_maintenance_project_ids
            )

    def action_view_linked_maintenance_projects(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Maintenance / Repair Projects'),
            'res_model': 'project.project',
            'view_mode': 'list,form',
            'domain': [('linked_asset_id', '=', self.id)],
        }
