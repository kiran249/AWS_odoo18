# -*- coding: utf-8 -*-
from odoo import models
from odoo.tools.float_utils import float_compare

class StockBackorderConfirmation(models.TransientModel):
    _inherit = 'stock.backorder.confirmation'
    

    def process_cancel_backorder(self):
        pickings_to_validate_ids = self.env.context.get('button_validate_picking_ids')
        if pickings_to_validate_ids:
            pickings = self.env['stock.picking'].browse(pickings_to_validate_ids)
            self._log_shortages(pickings)
        return super().process_cancel_backorder()
    def _log_shortages(self, pickings):
        Shortage = self.env['stock.shortage.line']
        for picking in pickings:
            for move in picking.move_ids:
                picked = move._get_picked_quantity()
                if float_compare(move.product_uom_qty, picked,
                                 precision_rounding=move.product_uom.rounding) > 0:
                    Shortage.create({
                        'picking_id': picking.id,
                        'move_id': move.id,
                        'product_id': move.product_id.id,
                        'location_id': move.location_id.id,
                        'location_dest_id': move.location_dest_id.id,
                        'demand_qty': move.product_uom_qty,
                        'received_qty': picked,
                        'shortage_qty': move.product_uom_qty - picked,
                        'product_uom_id': move.product_uom.id,
                    })