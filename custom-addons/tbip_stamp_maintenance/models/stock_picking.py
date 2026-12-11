# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

from .stock_lot import SERIAL_RE


class StockPicking(models.Model):
    _inherit = "stock.picking"

    has_stamp_lines = fields.Boolean(compute="_compute_has_stamp_lines", store=True)
    stamp_procurement_ref = fields.Char(
        string="Manifest / Delivery Reference", copy=False, index=True,
        help="Manifest or delivery note number of this stamp delivery, as "
             "checked on receipt (FIN.P05.1). Must be unique: the same "
             "delivery cannot be received twice.",
    )
    stamp_purpose = fields.Selection(
        selection=[
            ("transfer_agent", "Issued to Agent"),
            ("affix_sale", "Affixed / Sold"),
            ("office_transfer", "Transfer to Issuing Office"),
        ],
        string="Issuance Purpose", compute="_compute_stamp_purpose", store=True, readonly=False,
    )

    @api.depends("move_ids.product_id.is_stamp_product")
    def _compute_has_stamp_lines(self):
        for picking in self:
            picking.has_stamp_lines = any(picking.move_ids.mapped("product_id.is_stamp_product"))

    @api.depends("sale_id", "sale_id.stamp_sale_purpose", "interwarehouse_transfer_id")
    def _compute_stamp_purpose(self):
        for picking in self:
            if picking.sale_id:
                picking.stamp_purpose = picking.sale_id.stamp_sale_purpose
            elif picking.interwarehouse_transfer_id:
                picking.stamp_purpose = "office_transfer"
            elif not picking._origin.stamp_purpose:
                picking.stamp_purpose = False

    def _is_stamp_receipt(self):
        self.ensure_one()
        return (self.has_stamp_lines
                and self.picking_type_id.code == "incoming"
                and not self.is_adjustment)

    def _check_duplicate_stamp_reference(self):
        """FIN.P05.2 No Duplicate Import: the manifest / delivery reference
        is mandatory and can be received only once."""
        Log = self.env["stamp.receipt.log"]
        for picking in self:
            if not picking._is_stamp_receipt():
                continue
            reference = (picking.stamp_procurement_ref or "").strip()
            if not reference:
                raise UserError(
                    "Enter the Manifest / Delivery Reference before validating %s."
                    % picking.name
                )
            if Log.search_count([
                ("procurement_reference", "=", reference),
                ("picking_id", "!=", picking.id),
            ]):
                raise UserError(
                    "Manifest / delivery reference '%s' has already been received."
                    % reference
                )

    def _check_and_log_stamp_receipt(self):
        """FIN.P05.3 audit: one log per completed stamp receipt with the
        reference, source document, user, time and per-range quantity and
        value."""
        Log = self.env["stamp.receipt.log"]
        for picking in self:
            if not picking._is_stamp_receipt() or picking.state != "done":
                continue
            if Log.search_count([("picking_id", "=", picking.id)]):
                continue
            stamp_lines = picking.move_line_ids.filtered(
                lambda l: l.product_id.is_stamp_product)
            Log.create({
                "procurement_reference": picking.stamp_procurement_ref.strip(),
                "source_document": picking.origin,
                "picking_id": picking.id,
                "line_ids": [(0, 0, {
                    "product_id": ml.product_id.id,
                    "lot_id": ml.lot_id.id,
                    "start_serial": ml.lot_id.start_serial,
                    "end_serial": ml.lot_id.end_serial,
                    "quantity": ml.quantity,
                    "denomination_value": ml.product_id.stamp_face_value,
                }) for ml in stamp_lines],
            })
    
    def _create_receipt_lots(self):
        for picking in self:
            if picking.picking_type_id.code != "incoming":
                continue
            for move in picking.move_ids.filtered(
                lambda m: m.is_serial_range_tracked and m.start_serial and m.end_serial
                and not m.move_line_ids.filtered("lot_id")
            ):
                move._check_range_matches_quantity()
                lot = self.env["stock.lot"].create({
                    "product_id": move.product_id.id,
                    "company_id": move.company_id.id,
                    "start_serial": move.start_serial,
                    "end_serial": move.end_serial,
                    "name": "%s-%s" % (move.start_serial, move.end_serial),
                })
                move.move_line_ids.unlink()
                self.env["stock.move.line"].create({
                    "move_id": move.id, "picking_id": picking.id,
                    "product_id": move.product_id.id,
                    "product_uom_id": move.product_id.uom_id.id,
                    "location_id": move.location_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "lot_id": lot.id,
                    "quantity": move.product_uom_qty,
                    "picked": True,
                })

    def _check_adjustment_ready(self):
        res = super()._check_adjustment_ready()
        for rec in self:
            if not rec.is_adjustment:
                continue
            for move in rec.move_ids_without_package.filtered("is_serial_range_tracked"):
                move._check_adjustment_range_line_ready()
        return res

    def _apply_adjustment_picking(self):
        Quant = self.env["stock.quant"].sudo()
        Lot = self.env["stock.lot"].sudo()
        for rec in self:
            if not rec.is_adjustment:
                continue
            for move in rec.move_ids_without_package:
                if move.is_serial_range_tracked:
                    move._apply_range_adjustment()
                    continue
                # --- unchanged original tbip_inventory_base logic, copied
                # verbatim so non-range products behave exactly as before ---
                product = move.product_id
                location = move.adjustment_location_id
                if not product or not location:
                    continue
                tracking = product.tracking
                if tracking in ("lot", "serial") and move.adjustment_detail_ids:
                    for detail in move.adjustment_detail_ids:
                        lot = detail.lot_id
                        if not lot and detail.lot_name:
                            lot = Lot.create({
                                "name": detail.lot_name,
                                "product_id": product.id,
                                "company_id": rec.company_id.id,
                            })
                        cur = Quant._gather(product, location, lot_id=lot, strict=True)
                        cur_qty = sum(cur.mapped("quantity"))
                        if move.adjustment_type == "increase":
                            new_qty = cur_qty + detail.quantity
                        else:
                            new_qty = cur_qty - detail.quantity
                        rec._apply_quant(product, location, new_qty, lot=lot)
                else:
                    cur = Quant._gather(product, location)
                    cur_qty = sum(cur.mapped("quantity"))
                    if move.adjustment_type == "increase":
                        new_qty = cur_qty + move.adjustment_qty
                    else:
                        new_qty = cur_qty - move.adjustment_qty
                    rec._apply_quant(product, location, new_qty)
        return True
    
    def button_validate(self):
        for picking in self:
            if picking.picking_type_id.code != "incoming" and not picking.is_adjustment:
                missing = picking.move_ids.filtered(
                    lambda m: m.is_serial_range_tracked and not m.start_serial)
                if missing:
                    raise UserError(
                        "Enter the serial range (Start Serial) for: %s."
                        % ", ".join(missing.mapped("product_id.display_name")))
            picking._create_receipt_lots()
            if picking.has_stamp_lines and picking.picking_type_id.code != "incoming":
                if not picking.stamp_purpose:
                    raise UserError("Set the Stamp Issuance Purpose before validating.")
            for move in picking.move_ids.filtered(
                lambda m: m.is_serial_range_tracked and m.start_serial
                and picking.picking_type_id.code != "incoming"
            ):
                move._check_stamp_range_available()
                move._check_range_matches_quantity()
            picking._split_stamp_ranges()
        self._check_duplicate_stamp_reference()
        result = super().button_validate()
        # Ranges were split before validation; if Odoo stops at a wizard
        # (backorder / immediate transfer) instead of completing, roll back so
        # a retry doesn't find the range already split.
        range_pickings = self.filtered(
            lambda p: p.picking_type_id.code != "incoming" and not p.is_adjustment
            and any(m.is_serial_range_tracked and m.start_serial for m in p.move_ids)
        )
        if isinstance(result, dict) and range_pickings.filtered(lambda p: p.state != "done"):
            raise UserError(
                "Stamp / serial-range transfers must be validated in full: "
                "set the done quantity equal to the range on every line."
            )
        self._check_and_log_stamp_receipt()
        return result

    def _split_stamp_ranges(self):
        Lot = self.env["stock.lot"]
        status_map = {"affix_sale": "sold", "transfer_agent": "issued"}
        for picking in self:
            if picking.picking_type_id.code == "incoming":
                continue
            for move in picking.move_ids.filtered(
                lambda m: m.is_serial_range_tracked and m.start_serial
            ):
                start_match = SERIAL_RE.match(move.start_serial or "")
                end_match = SERIAL_RE.match(move.end_serial or "")
                if not (start_match and end_match):
                    raise UserError(
                        "Could not read a valid range from %s to %s on %s."
                        % (move.start_serial, move.end_serial, move.product_id.display_name)
                    )
                split_start = int(start_match.group(2))
                split_end = int(end_match.group(2))
                start_lot = Lot.find_status_for_serial(move.product_id.id, move.start_serial)

                if move.is_stamp_product:
                    new_status = status_map.get(picking.stamp_purpose, "in_stock")
                    split_lot = start_lot.action_split_range(
                        "stamp_status", split_start, split_end, new_status, "in_stock"
                    )
                else:
                    split_lot = start_lot.action_split_generic_range(split_start, split_end)

                move.move_line_ids.unlink()
                move.product_uom_qty = split_lot.range_quantity
                self.env["stock.move.line"].create({
                    "move_id": move.id, "picking_id": picking.id,
                    "product_id": move.product_id.id,
                    "product_uom_id": move.product_id.uom_id.id,
                    "location_id": move.location_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "lot_id": split_lot.id,
                    "quantity": split_lot.range_quantity,
                    "picked": True,
                })