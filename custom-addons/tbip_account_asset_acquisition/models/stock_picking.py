from odoo import _, api, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # ------------------------------------------------------------------
    # Aggregate view of assets generated across all moves in this
    # picking. Purely computed - the source of truth is the m2m on
    # stock.move.
    # ------------------------------------------------------------------
    asset_registry_count = fields.Integer(
        compute='_compute_asset_registry_count',
        string='Assets Generated',
    )

    @api.depends('move_ids.asset_registry_ids')
    def _compute_asset_registry_count(self):
        for picking in self:
            picking.asset_registry_count = sum(
                len(move.asset_registry_ids)
                for move in picking.move_ids
            )

    # ------------------------------------------------------------------
    # Validation hook - runs the asset generation for each eligible
    # move once the picking has transitioned to done.
    #
    # _action_done is the standard hook for "picking validated" in
    # Odoo 18. It is invoked from button_validate and from
    # backorder-completion paths; the per-move idempotency guard
    # (asset_registry_ids populated) prevents duplicate assets
    # when the method fires more than once for a picking's lifecycle.
    # ------------------------------------------------------------------
    def _action_done(self):
        res = super()._action_done()
        for picking in self:
            if (
                picking.state == 'done'
                and picking.picking_type_code == 'incoming'
            ):
                for move in picking.move_ids:
                    move._create_asset_registry_records()
        return res

    # ------------------------------------------------------------------
    # Smart-button target - lists all assets generated from this
    # picking, aggregated across its move lines.
    # ------------------------------------------------------------------
    def action_view_generated_assets(self):
        self.ensure_one()
        asset_ids = self.move_ids.mapped('asset_registry_ids').ids
        return {
            'type': 'ir.actions.act_window',
            'name': _('Assets Generated'),
            'res_model': 'asset.asset',
            'view_mode': 'list,form',
            'domain': [('id', 'in', asset_ids)],
        }
