# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

class StockInterwarehouseTransfer(models.Model):
    _inherit = "stock.interwarehouse.transfer"

    has_cheque_lines = fields.Boolean(compute="_compute_has_cheque_lines", store=True)

    @api.depends("line_ids.product_id.is_cheque_product")
    def _compute_has_cheque_lines(self):
        for transfer in self:
            transfer.has_cheque_lines = any(
                transfer.line_ids.mapped("product_id.is_cheque_product")
            )

class StockInterwarehouseTransferLine(models.Model):
    _inherit = "stock.interwarehouse.transfer.line"

    is_cheque_product = fields.Boolean(related="product_id.is_cheque_product")
    cheque_transfer_location_id = fields.Many2one(
        related="transfer_id.location_id", string="Cheque Search Location",
    )
    cheque_book_ids = fields.Many2many(
        "cheque.book", string="Cheque Books",
        domain="[('product_id', '=', product_id), ('state', '=', 'approved'), "
               "('location_id', '=', cheque_transfer_location_id)]",
    )

    @api.onchange("cheque_book_ids")
    def _onchange_cheque_book_ids_set_qty(self):
        for line in self:
            if line.is_cheque_product:
                line.product_uom_qty = len(line.cheque_book_ids)

    def write(self, vals):
        if {"cheque_book_ids", "product_uom_qty"} & set(vals):
            for line in self.filtered("is_cheque_product"):
                if line.transfer_id.state in ("confirmed", "in_transit", "done", "cancelled"):
                    raise UserError(
                        "The chequebooks of %s cannot be changed after the "
                        "transfer is confirmed. Cancel it and create a new one."
                        % line.product_id.display_name
                    )
        return super().write(vals)

    def _check_cheque_books_match_quantity(self):
        for line in self.filtered("is_cheque_product"):
            if len(line.cheque_book_ids) != line.product_uom_qty:
                raise UserError(
                    "%s: quantity (%s) doesn't match the number of "
                    "selected Cheque Books (%s)."
                    % (line.product_id.display_name, line.product_uom_qty, len(line.cheque_book_ids))
                )

    @api.depends("lot_detail_ids.quantity", "tracking", "is_cheque_product", "cheque_book_ids")
    def _compute_product_uom_qty(self):
        cheque_lines = self.filtered("is_cheque_product")
        for line in cheque_lines:
            line.product_uom_qty = line.product_uom_qty or 0.0   # keep user-entered value
        super(StockInterwarehouseTransferLine, self - cheque_lines)._compute_product_uom_qty()

    def _inverse_product_uom_qty(self):
        cheque_lines = self.filtered("is_cheque_product")
        super(StockInterwarehouseTransferLine, self - cheque_lines)._inverse_product_uom_qty()

    def _get_stock_move_vals(self, picking_type, location, location_dest, group, qty=None):
        vals = super()._get_stock_move_vals(picking_type, location, location_dest, group, qty=qty)
        if self.is_cheque_product:
            vals["cheque_book_ids"] = [(6, 0, self.cheque_book_ids.ids)]
        return vals