# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

from .stock_lot import SERIAL_RE


class SaleOrder(models.Model):
    _inherit = "sale.order"

    stamp_sale_purpose = fields.Selection(
        selection=[
            ("affix_sale", "Affixed / Sold"),
            ("transfer_agent", "Issued to Agent"),
        ],
        string="Stamp Sale Purpose", default="affix_sale",
    )
    has_stamp_lines = fields.Boolean(compute="_compute_has_stamp_lines", store=True)

    @api.depends("order_line.product_id.is_stamp_product")
    def _compute_has_stamp_lines(self):
        for order in self:
            order.has_stamp_lines = any(order.order_line.mapped("product_id.is_stamp_product"))

    def action_confirm(self):
        for order in self:
            for line in order.order_line.filtered(
                lambda l: l.product_id.is_serial_range_tracked and l.start_serial and l.end_serial
            ):
                line._check_stamp_range_available()
                line._check_range_matches_quantity()
        res = super().action_confirm()
        for order in self:
            for line in order.order_line.filtered(lambda l: l.start_serial and l.end_serial):
                moves = line.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
                moves.write({
                    "start_serial": line.start_serial,
                    "end_serial": line.end_serial,
                    "source_lot_id": line.source_lot_id.id,
                })
        return res


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    is_stamp_product = fields.Boolean(related="product_id.is_stamp_product")
    start_serial = fields.Char(string="Start Serial")
    end_serial = fields.Char(string="End Serial")
    stamp_location_id = fields.Many2one(
        related="order_id.warehouse_id.view_location_id", string="Stamp Search Location",
    )
    source_lot_id = fields.Many2one(
        "stock.lot", string="Available Range",
        domain="[('product_id', '=', product_id), ('stamp_status', '=', 'in_stock')]",
    )
    is_serial_range_tracked = fields.Boolean(related="product_id.is_serial_range_tracked")

    @api.depends("product_id", "product_uom", "product_uom_qty")
    def _compute_price_unit(self):
        """Stamp lines are priced at the face value (denomination) of the
        selected stamp product. Stamps with no denomination (face value 0)
        and every other product keep the standard Odoo price."""
        super()._compute_price_unit()
        for line in self:
            if line.qty_invoiced > 0:
                continue  # same lines the standard method leaves untouched
            face_value = line.product_id.stamp_face_value
            if line.product_id.is_stamp_product and face_value:
                line.price_unit = face_value
    
    @api.onchange("source_lot_id")
    def _onchange_source_lot(self):
        for line in self:
            if line.source_lot_id:
                line.start_serial = line.source_lot_id.start_serial

    @api.onchange("start_serial", "product_uom_qty")
    def _onchange_start_serial_fill_end(self):
        for line in self:
            if not (line.is_serial_range_tracked and line.start_serial and line.product_uom_qty):
                continue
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
        for line in self.filtered("is_serial_range_tracked"):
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
                    "Serial range %s to %s covers %s units, but Quantity "
                    "is set to %s. These must match exactly for %s."
                    % (line.start_serial, line.end_serial, actual,
                       line.product_uom_qty, line.product_id.display_name)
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
        status_field = "stamp_status" if self.is_stamp_product else "range_state"
        open_status = "in_stock" if self.is_stamp_product else "available"
        split_end = int(end_match.group(2))
        if split_end > lot.end_number:
            raise UserError(
                "%s to %s is not fully available - only up to %s is "
                "currently in the same range (lot %s)."
                % (self.start_serial, self.end_serial, lot.end_serial, lot.name)
            )
        if lot[status_field] != open_status:
            raise UserError(
                "Serials %s to %s are currently '%s', not %s, and cannot "
                "be sold." % (self.start_serial, self.end_serial, lot[status_field], open_status)
            )