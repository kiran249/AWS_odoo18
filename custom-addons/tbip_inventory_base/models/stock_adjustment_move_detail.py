# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class StockAdjustmentMoveDetail(models.Model):
    _name = "stock.adjustment.move.detail"
    _description = "Stock Adjustment Move Detail (Lot/Serial)"

    move_id = fields.Many2one(
        "stock.move",
        string="Move",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        related="move_id.company_id", store=True, string="Company"
    )
    product_id = fields.Many2one(
        related="move_id.product_id", store=True, string="Product"
    )
    location_id = fields.Many2one(
        related="move_id.adjustment_location_id", store=True, string="Location"
    )
    tracking = fields.Selection(
        related="move_id.tracking", store=True, string="Tracking"
    )

    lot_id = fields.Many2one(
        "stock.lot",
        string="Lot/Serial",
        domain="[('product_id', '=', product_id)]",
    )
    lot_name = fields.Char(string="New Lot/Serial")

    current_lot_qty = fields.Float(
        string="Current Qty",
        compute="_compute_current_lot_qty",
        digits="Product Unit of Measure",
    )
    quantity = fields.Float(
        string="Adjust Qty",
        required=True,
        digits="Product Unit of Measure",
    )

    @api.depends("lot_id", "location_id", "product_id")
    def _compute_current_lot_qty(self):
        Quant = self.env["stock.quant"]
        for rec in self:
            if rec.lot_id and rec.location_id and rec.product_id:
                quants = Quant._gather(
                    rec.product_id, rec.location_id, lot_id=rec.lot_id, strict=True
                )
                rec.current_lot_qty = sum(quants.mapped("quantity"))
            else:
                rec.current_lot_qty = 0.0

    @api.constrains("tracking", "quantity")
    def _check_serial_quantity(self):
        for rec in self:
            if rec.tracking == "serial" and rec.quantity not in (0.0, 1.0):
                raise ValidationError(
                    _(
                        "Serial-tracked products can only be adjusted by a "
                        "quantity of 1 per serial number (product %s)."
                    )
                    % rec.product_id.display_name
                )

    @api.constrains("lot_id", "lot_name", "tracking")
    def _check_lot_present(self):
        for rec in self:
            if rec.tracking in ("lot", "serial") and not (
                rec.lot_id or rec.lot_name
            ):
                raise ValidationError(
                    _(
                        "Each detail row for a tracked product must have a "
                        "lot/serial (product %s)."
                    )
                    % rec.product_id.display_name
                )
