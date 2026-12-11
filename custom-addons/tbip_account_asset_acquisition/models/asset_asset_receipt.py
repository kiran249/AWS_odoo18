from odoo import fields, models


class Asset(models.Model):
    _inherit = 'asset.asset'

    # ------------------------------------------------------------------
    # Inverse of stock.move.asset_registry_ids, mounted on the SAME
    # relation table. Retained because it stores the actual asset<->
    # move link and drives receipt-side idempotency (a move that has
    # already produced assets is not reprocessed). No longer surfaced
    # as a dedicated form tab - the asset is now linked to its product
    # via the standard product_id field (defined on the base
    # asset.asset model) and to its provenance via the two reference
    # fields below.
    # ------------------------------------------------------------------
    source_move_ids = fields.Many2many(
        'stock.move',
        'tbip_stock_move_asset_registry_rel',
        'asset_id',
        'move_id',
        string='Source Receipt Lines',
        readonly=True,
        copy=False,
    )

    # ------------------------------------------------------------------
    # Provenance references for receipt-generated assets. Both are
    # plain, readonly links populated at creation time from the
    # originating stock move. product_id (base field) already carries
    # the product; these two carry the receipt and the purchase order
    # so an officer can trace the asset back to its source documents.
    # ------------------------------------------------------------------
    source_receipt_id = fields.Many2one(
        'stock.picking',
        string='Source Receipt',
        readonly=True,
        copy=False,
        help='Incoming receipt (stock picking) whose validation '
             'produced this asset.',
    )
    source_purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Contract/Purchase Order',
        readonly=True,
        copy=False,
        help='Purchase order the source receipt line originated from, '
             'when the receipt came from a PO.',
    )

   