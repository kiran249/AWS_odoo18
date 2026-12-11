# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

from .stock_lot import SERIAL_RE

class StockInterwarehouseTransfer(models.Model):
    _inherit = "stock.interwarehouse.transfer"

    has_stamp_lines = fields.Boolean(compute="_compute_has_stamp_lines", store=True)

    @api.depends("line_ids.product_id.is_stamp_product")
    def _compute_has_stamp_lines(self):
        for transfer in self:
            transfer.has_stamp_lines = any(
                transfer.line_ids.mapped("product_id.is_stamp_product"))

class StockInterwarehouseTransferLine(models.Model):
    _inherit = "stock.interwarehouse.transfer.line"

    is_stamp_product = fields.Boolean(related="product_id.is_stamp_product")
    is_serial_range_tracked = fields.Boolean(related="product_id.is_serial_range_tracked")
    source_lot_id = fields.Many2one(
        "stock.lot", string="Available Range",
        domain="[('product_id', '=', product_id), ('stamp_status', '=', 'in_stock')]",
    )
    start_serial = fields.Char(string="Start Serial")
    end_serial = fields.Char(string="End Serial")
    stamp_location_id = fields.Many2one(
        related="transfer_id.location_id", string="Stamp Search Location",
    )

    @api.onchange("source_lot_id")
    def _onchange_source_lot(self):
        for line in self:
            if line.source_lot_id:
                line.start_serial = line.source_lot_id.start_serial

    @api.onchange("start_serial", "product_uom_qty")
    def _onchange_start_serial_fill_end(self):
        for line in self:
            if not (line.is_stamp_product and line.start_serial and line.product_uom_qty):
                continue
            start_match = SERIAL_RE.match(line.start_serial)
            if not start_match:
                return {"warning": {"title": "Invalid start serial",
                                     "message": "Must end in a number, e.g. JS5K-000001."}}
            prefix, digits = start_match.groups()
            width = len(digits)
            end_number = int(digits) + int(line.product_uom_qty) - 1
            line.end_serial = "%s%0*d" % (prefix, width, end_number)

    def _check_range_matches_quantity(self):
        for line in self.filtered("is_stamp_product"):
            if not (line.start_serial and line.end_serial):
                continue
            start_match = SERIAL_RE.match(line.start_serial)
            end_match = SERIAL_RE.match(line.end_serial)
            if not (start_match and end_match):
                raise UserError(
                    "Invalid serial range on %s: '%s' to '%s'."
                    % (line.product_id.display_name, line.start_serial, line.end_serial)
                )
            actual = int(end_match.group(2)) - int(start_match.group(2)) + 1
            if actual != line.product_uom_qty:
                raise UserError(
                    "Serial range %s to %s covers %s units, but Quantity is "
                    "%s. These must match exactly for %s."
                    % (line.start_serial, line.end_serial, actual,
                       line.product_uom_qty, line.product_id.display_name)
                )

    @api.constrains("start_serial", "end_serial", "product_uom_qty", "is_stamp_product")
    def _check_stamp_range_matches_quantity(self):
        self._check_range_matches_quantity()


    @api.depends(
        "lot_detail_ids.quantity", "tracking",
        "is_stamp_product", "start_serial", "end_serial",
    )
    def _compute_product_uom_qty(self):
        stamp_lines = self.filtered("is_stamp_product")
        for line in stamp_lines:
            line.product_uom_qty = line.product_uom_qty or 0.0
        super(StockInterwarehouseTransferLine, self - stamp_lines)._compute_product_uom_qty()

    def _inverse_product_uom_qty(self):
        stamp_lines = self.filtered("is_stamp_product")
        super(StockInterwarehouseTransferLine, self - stamp_lines)._inverse_product_uom_qty()

    def _get_stock_move_vals(self, picking_type, location, location_dest, group, qty=None):
        vals = super()._get_stock_move_vals(picking_type, location, location_dest, group, qty=qty)
        if self.is_stamp_product:
            vals["start_serial"] = self.start_serial
            vals["end_serial"] = self.end_serial
        return vals