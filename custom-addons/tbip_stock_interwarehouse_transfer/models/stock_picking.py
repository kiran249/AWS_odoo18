# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models, api


class StockPicking(models.Model):
    _inherit = "stock.picking"

    interwarehouse_transfer_id = fields.Many2one(
        "stock.interwarehouse.transfer", string="Inter-WH Transfer", copy=False
    )

    def _create_backorder_picking(self):
        backorder = super()._create_backorder_picking()
        backorder.interwarehouse_transfer_id = self.interwarehouse_transfer_id
        return backorder

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_iwt_segments()
        return records

    def _sync_iwt_segments(self):
        """Copy segments from the IWT header onto each picking.

        Outgoing picking  → from-side segments  (segment1..6)
        Incoming picking  → to-side segments    (to_segment1..6)
        Non-IWT pickings  → fall back to location-based logic (unchanged).

        Written with sudo(): the incoming leg carries the destination
        warehouse's segment1, which the confirming user normally has no
        access to.
        """
        SEGMENT_FIELDS = ['segment1', 'segment3', 'segment4', 'segment5', 'segment6']

        for picking in self:
            iwt = picking.interwarehouse_transfer_id

            if not iwt:
                # Non-IWT picking: keep original location-based fallback
                if picking.location_id:
                    picking.sudo().write({
                        f: picking.location_id[f].id for f in SEGMENT_FIELDS
                    })
                continue

            # Outgoing leg → from-warehouse segments (segment*)
            # Incoming leg → to-warehouse segments   (to_segment*)
            prefix = '' if picking.picking_type_id.code == 'outgoing' else 'to_'
            picking.sudo().write({
                f: iwt[prefix + f].id for f in SEGMENT_FIELDS
            })