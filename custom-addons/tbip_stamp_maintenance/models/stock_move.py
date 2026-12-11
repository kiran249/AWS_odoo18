# -*- coding: utf-8 -*-
from odoo import fields, models, api
from odoo.exceptions import UserError

from .stock_lot import SERIAL_RE

class StockMove(models.Model):
    _inherit = "stock.move"

    start_serial = fields.Char(string="Start Serial")
    end_serial = fields.Char(string="End Serial")
    source_lot_id = fields.Many2one(
        "stock.lot", string="Available Range",
        domain="[('product_id', '=', product_id), ('stamp_status', '=', 'in_stock'), "
               "('current_location_ids', 'in', [location_id])]",
    )
    is_stamp_product = fields.Boolean(related="product_id.is_stamp_product")
    is_serial_range_tracked = fields.Boolean(related="product_id.is_serial_range_tracked")
    stamp_issue_purpose = fields.Selection(
        selection=[
            ("transfer_agent", "Issued to Agent"),
            ("affix_sale", "Affixed / Sold"),
        ],
        string="Stamp Issuance Purpose",
        help="Required when this Stock Adjustment line decreases stamp stock.",
    )

    @api.onchange("start_serial", "adjustment_qty")
    def _onchange_start_serial_fill_end_adjustment(self):
        for move in self:
            if not (move.is_serial_range_tracked and move.start_serial and move.adjustment_qty):
                continue
            start_match = SERIAL_RE.match(move.start_serial)
            if not start_match:
                return {"warning": {"title": "Invalid start serial",
                                     "message": "Must end in a number, e.g. JS5K-000001."}}
            prefix, digits = start_match.groups()
            width = len(digits)
            end_number = int(digits) + int(move.adjustment_qty) - 1
            move.end_serial = "%s%0*d" % (prefix, width, end_number)

    @api.depends(
        "adjustment_detail_ids.quantity", "tracking",
        "is_serial_range_tracked", "start_serial", "end_serial",
    )
    def _compute_adjustment_qty(self):
        for move in self:
            if move.is_serial_range_tracked:
                continue  # qty is manually typed / derived from the range instead
            if move.tracking in ("lot", "serial"):
                move.adjustment_qty = sum(move.adjustment_detail_ids.mapped("quantity"))
            else:
                move.adjustment_qty = move.adjustment_qty or 0.0

    def _inverse_adjustment_qty(self):
        for move in self:
            if move.is_serial_range_tracked:
                continue
            if move.tracking in ("lot", "serial"):
                move.adjustment_qty = sum(move.adjustment_detail_ids.mapped("quantity"))

    def _check_range_matches_adjustment_quantity(self):
        for move in self.filtered("is_serial_range_tracked"):
            if not (move.start_serial and move.end_serial):
                continue
            start_match = SERIAL_RE.match(move.start_serial)
            end_match = SERIAL_RE.match(move.end_serial)
            if not (start_match and end_match):
                raise UserError(
                    "Invalid serial range on %s: '%s' to '%s'."
                    % (move.product_id.display_name, move.start_serial, move.end_serial)
                )
            actual = int(end_match.group(2)) - int(start_match.group(2)) + 1
            if actual != move.adjustment_qty:
                raise UserError(
                    "Serial range %s to %s covers %s units, but Quantity is "
                    "%s. These must match exactly for %s."
                    % (move.start_serial, move.end_serial, actual,
                       move.adjustment_qty, move.product_id.display_name)
                )

    def _check_adjustment_range_line_ready(self):
        self.ensure_one()
        self._check_range_matches_adjustment_quantity()
        if self.adjustment_type == "decrease" and self.is_stamp_product and not self.stamp_issue_purpose:
            raise UserError(
                "Set the Stamp Issuance Purpose for %s." % self.product_id.display_name
            )

    def _register_stamp_adjustment_log(self):
        self.ensure_one()
        Log = self.env["stamp.receipt.log"]
        reference = "%s/%s" % (self.picking_id.name, self.id)
        if Log.search_count([("procurement_reference", "=", reference)]):
            raise UserError("This adjustment line has already been applied.")
        Log.create({
            "procurement_reference": reference,
            "source_document": self.picking_id.name,
            "picking_id": self.picking_id.id,
            "line_ids": [(0, 0, {
                "product_id": self.product_id.id,
                "start_serial": self.start_serial,
                "end_serial": self.end_serial,
                "quantity": self.adjustment_qty,
                "denomination_value": self.product_id.stamp_face_value,
            })],
        })

    def _apply_range_adjustment(self):
        self.ensure_one()
        Lot = self.env["stock.lot"].sudo()
        Quant = self.env["stock.quant"].sudo()
        start_match = SERIAL_RE.match(self.start_serial or "")
        end_match = SERIAL_RE.match(self.end_serial or "")
        split_start, split_end = int(start_match.group(2)), int(end_match.group(2))

        if self.adjustment_type == "increase":
            lot = Lot.create({
                "product_id": self.product_id.id,
                "company_id": self.company_id.id,
                "start_serial": self.start_serial,
                "end_serial": self.end_serial,
                "name": "%s-%s" % (self.start_serial, self.end_serial),
            })
            self._register_stamp_adjustment_log()
            Quant.with_context(inventory_mode=True).create({
                "product_id": self.product_id.id,
                "location_id": self.adjustment_location_id.id,
                "lot_id": lot.id,
                "inventory_quantity": lot.range_quantity,
            }).action_apply_inventory()
        else:
            start_lot = Lot.find_status_for_serial(self.product_id.id, self.start_serial)
            if not Quant.search_count([
                ("lot_id", "=", start_lot.id),
                ("location_id", "child_of", self.adjustment_location_id.id),
                ("quantity", ">", 0),
            ]):
                raise UserError(
                    "Serials %s to %s are not held at %s."
                    % (self.start_serial, self.end_serial,
                       self.adjustment_location_id.display_name)
                )
            if split_end > start_lot.end_number:
                raise UserError(
                    "%s to %s is not fully available (lot %s)."
                    % (self.start_serial, self.end_serial, start_lot.name)
                )
            if self.is_stamp_product:
                new_status = "sold" if self.stamp_issue_purpose == "affix_sale" else "issued"
                split_lot = start_lot.action_split_range(
                    "stamp_status", split_start, split_end, new_status, "in_stock"
                )
            else:
                split_lot = start_lot.action_split_generic_range(split_start, split_end)
            existing_quants = Quant.search([
                ("lot_id", "=", split_lot.id),
                ("location_id", "=", self.adjustment_location_id.id),
            ])
            for quant in existing_quants:
                if quant.quantity > 0:
                    Quant.with_context(inventory_mode=True).create({
                        "product_id": quant.product_id.id,
                        "location_id": quant.location_id.id,
                        "lot_id": split_lot.id,
                        "inventory_quantity": 0,
                    }).action_apply_inventory()

    @api.onchange("source_lot_id")
    def _onchange_source_lot(self):
        for move in self:
            if move.source_lot_id:
                move.start_serial = move.source_lot_id.start_serial

    @api.onchange("start_serial", "product_uom_qty")
    def _onchange_start_serial_fill_end(self):
        for move in self:
            if not (move.is_serial_range_tracked and move.start_serial and move.product_uom_qty):
                continue
            start_match = SERIAL_RE.match(move.start_serial)
            if not start_match:
                return {"warning": {"title": "Invalid start serial",
                                     "message": "Must end in a number, e.g. JS5K-000001."}}
            prefix, digits = start_match.groups()
            width = len(digits)
            end_number = int(digits) + int(move.product_uom_qty) - 1
            move.end_serial = "%s%0*d" % (prefix, width, end_number)

    def _check_range_matches_quantity(self):
        for move in self.filtered("is_serial_range_tracked"):
            if not (move.start_serial and move.end_serial):
                continue
            start_match = SERIAL_RE.match(move.start_serial)
            end_match = SERIAL_RE.match(move.end_serial)
            if not (start_match and end_match):
                raise UserError(
                    "Invalid serial range on %s: '%s' to '%s'."
                    % (move.product_id.display_name, move.start_serial, move.end_serial)
                )
            actual = int(end_match.group(2)) - int(start_match.group(2)) + 1
            if actual != move.product_uom_qty:
                raise UserError(
                    "Serial range %s to %s covers %s units, but Quantity is "
                    "%s. These must match exactly for %s."
                    % (move.start_serial, move.end_serial, actual,
                       move.product_uom_qty, move.product_id.display_name)
                )

    def _check_stamp_range_available(self):
        self.ensure_one()
        Lot = self.env["stock.lot"]
        start_match = SERIAL_RE.match(self.start_serial or "")
        end_match = SERIAL_RE.match(self.end_serial or "")
        if not (start_match and end_match):
            raise UserError(
                "Invalid serial range on %s: '%s' to '%s'."
                % (self.product_id.display_name, self.start_serial, self.end_serial)
            )
        lot = Lot.find_status_for_serial(self.product_id.id, self.start_serial)
        if not lot:
            raise UserError(
                "Serial %s of %s is not registered in stock."
                % (self.start_serial, self.product_id.display_name)
            )
        if not self.env["stock.quant"].search_count([
            ("lot_id", "=", lot.id),
            ("location_id", "child_of", self.location_id.id),
            ("quantity", ">", 0),
        ]):
            raise UserError(
                "Serials %s to %s are not held at %s."
                % (self.start_serial, self.end_serial, self.location_id.display_name)
            )
        split_end = int(end_match.group(2))
        status_field = "stamp_status" if self.is_stamp_product else "range_state"
        open_status = "in_stock" if self.is_stamp_product else "available"
        if split_end > lot.end_number:
            raise UserError(
                "%s to %s is not fully available - only up to %s is "
                "currently in the same range (found in lot %s, status %s)."
                % (self.start_serial, self.end_serial, lot.end_serial, lot.name, lot[status_field])
            )
        if lot[status_field] != open_status:
            raise UserError(
                "Serials %s to %s are currently '%s', not %s, and "
                "cannot be issued." % (self.start_serial, self.end_serial, lot[status_field], open_status)
            )
