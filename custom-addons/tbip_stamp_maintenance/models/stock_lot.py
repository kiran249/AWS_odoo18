# -*- coding: utf-8 -*-
import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

SERIAL_RE = re.compile(r"^(.*?)(\d+)$")


class StockLot(models.Model):
    _inherit = "stock.lot"

    is_stamp_product = fields.Boolean(related="product_id.is_stamp_product", store=True, index=True)
    is_serial_range_tracked = fields.Boolean(related="product_id.is_serial_range_tracked", store=True, index=True)

    stamp_status = fields.Selection(
        selection=[
            ("in_stock", "In Stock"),
            ("issued", "Issued to Agent"),
            ("sold", "Sold / Affixed"),
            ("cancelled", "Cancelled"),
        ],
        string="Stamp Status", default="in_stock", tracking=True, copy=False,
        help="Stamp-specific status field. Any future serial-range "
             "tracked product would define its own status field the "
             "same way, and pass its name into action_split_range.",
    )
    denomination_value = fields.Float(
        related="product_id.stamp_face_value", store=True,
        digits='Product Price',
    )
    currency_id = fields.Many2one(related="product_id.currency_id")

    start_serial = fields.Char(string="Start Serial")
    end_serial = fields.Char(string="End Serial")
    serial_prefix = fields.Char(compute="_compute_serial_parts", store=True)
    start_number = fields.Integer(compute="_compute_serial_parts", store=True)
    end_number = fields.Integer(compute="_compute_serial_parts", store=True)
    serial_digit_width = fields.Integer(compute="_compute_serial_parts", store=True)
    range_quantity = fields.Integer(string="Units in Range", compute="_compute_serial_parts", store=True)
    range_state = fields.Selection(
        selection=[
            ("available", "Available"),
            ("consumed", "Consumed"),
        ],
        string="Range State", default="available", tracking=True, copy=False,
        help="Generic state for any serial-range tracked product with no "
             "richer status of its own. 'Available' can still be split; "
             "'Consumed' means it's been issued/used/removed from stock.",
    )
    contains_serial = fields.Char(
        string="Serial Number", compute="_compute_contains_serial",
        search="_search_contains_serial",
        help="Search helper: finds the range that contains a given serial.",
    )
    current_location_ids = fields.Many2many(
        "stock.location", string="Current Locations",
        compute="_compute_current_location_ids",
        search="_search_current_location_ids",
    )

    @api.constrains("stamp_status", "is_stamp_product")
    def _check_stamp_status_set(self):
        for lot in self:
            if lot.is_stamp_product and not lot.stamp_status:
                raise ValidationError("Stamp Status is required for stamp range %s." % lot.name)

    def _compute_contains_serial(self):
        for lot in self:
            lot.contains_serial = False

    @api.model
    def _search_contains_serial(self, operator, value):
        match = SERIAL_RE.match((value or "").strip())
        if not match:
            return [("id", "=", 0)]
        prefix, digits = match.groups()
        number = int(digits)
        return [
            ("serial_prefix", "=", prefix),
            ("serial_digit_width", "=", len(digits)),
            ("start_number", "<=", number),
            ("end_number", ">=", number),
        ]
    
    def _stamp_holding_location(self):
        """Internal location currently holding this range (if any)."""
        self.ensure_one()
        quant = self.env["stock.quant"].search([
            ("lot_id", "=", self.id),
            ("quantity", ">", 0),
            ("location_id.usage", "=", "internal"),
        ], order="quantity desc", limit=1)
        return quant.location_id

    def action_open_cancel_stamps(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Cancel Stamps",
            "res_model": "stamp.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_lot_id": self.id},
        }
    
    def _compute_current_location_ids(self):
        Quant = self.env["stock.quant"]
        for lot in self:
            quants = Quant.search([
                ("lot_id", "=", lot.id),
                ("quantity", ">", 0),
            ])
            lot.current_location_ids = quants.mapped("location_id")

    @api.model
    def _search_current_location_ids(self, operator, value):
        """Translates a domain on current_location_ids into a real
        search against stock.quant, so this non-stored field can still
        be used in domain strings (e.g. the Available Range picker)."""
        Quant = self.env["stock.quant"]
        quant_domain = [("quantity", ">", 0)]
        if operator == "in":
            quant_domain.append(("location_id", "in", value if isinstance(value, (list, tuple)) else [value]))
        elif operator == "child_of":
            quant_domain.append(("location_id", "child_of", value))
        else:
            quant_domain.append(("location_id", operator, value))
        lot_ids = Quant.search(quant_domain).mapped("lot_id").ids
        return [("id", "in", lot_ids)]

    @api.depends("start_serial", "end_serial")
    def _compute_serial_parts(self):
        for lot in self:
            start_match = SERIAL_RE.match(lot.start_serial or "")
            end_match = SERIAL_RE.match(lot.end_serial or "")
            if not (start_match and end_match):
                lot.serial_prefix = False
                lot.start_number = lot.end_number = 0
                lot.serial_digit_width = 0
                lot.range_quantity = 0
                continue
            sp, sd = start_match.groups()
            ep, ed = end_match.groups()
            if sp != ep or len(sd) != len(ed):
                lot.serial_prefix = False
                lot.start_number = lot.end_number = 0
                lot.serial_digit_width = 0
                lot.range_quantity = 0
                continue
            lot.serial_prefix = sp
            lot.start_number = int(sd)
            lot.end_number = int(ed)
            lot.serial_digit_width = len(sd)
            lot.range_quantity = lot.end_number - lot.start_number + 1

    @api.constrains("start_serial", "end_serial", "product_id")
    def _check_range_valid(self):
        for lot in self:
            if not lot.is_serial_range_tracked:
                continue
            if not lot.serial_prefix:
                raise ValidationError(
                    "'%s' to '%s' is not a valid range: both must share the "
                    "same prefix and digit width, e.g. JS5K-000001 to "
                    "JS5K-010000." % (lot.start_serial, lot.end_serial)
                )
            if lot.end_number < lot.start_number:
                raise ValidationError("End serial must not be before start serial (%s)." % lot.name)

    def _format_serial(self, number):
        self.ensure_one()
        return "%s%0*d" % (self.serial_prefix, self.serial_digit_width, number)

    @api.model
    def find_status_for_serial(self, product_id, serial):
        match = SERIAL_RE.match(serial or "")
        if not match:
            raise UserError("'%s' is not a recognisable serial." % serial)
        prefix, digits = match.groups()
        number = int(digits)
        lot = self.search([
            ("product_id", "=", product_id),
            ("serial_prefix", "=", prefix),
            ("serial_digit_width", "=", len(digits)),
            ("start_number", "<=", number),
            ("end_number", ">=", number),
        ], limit=1)
        if not lot:
            raise UserError("No range found containing serial '%s' for this product." % serial)
        return lot

    
    def _set_range_state(self, state):
        for lot in self.filtered("is_serial_range_tracked"):
            if lot.range_state != state:
                lot.message_post(body="Range state changed: %s -> %s" % (lot.range_state, state))
                lot.range_state = state
    
    def _set_status(self, status_field, status):
        """Generic status setter, logged to chatter. Any serial-range
        tracked product calls this with its own status field name."""
        for lot in self.filtered("is_serial_range_tracked"):
            if lot[status_field] != status:
                lot.message_post(body="%s changed: %s -> %s" % (status_field, lot[status_field], status))
                lot[status_field] = status

    def action_split_generic_range(self, split_start, split_end):
        """Plain generic split - no product-specific status field needed.
        Splits [split_start, split_end] out into a new lot marked
        Consumed, shrinking this one to whatever remains Available."""
        self.ensure_one()
        if split_start < self.start_number or split_end > self.end_number:
            raise UserError(
                "Requested range %s-%s is not fully contained within %s "
                "(%s-%s)." % (self._format_serial(split_start), self._format_serial(split_end),
                              self.name, self.start_serial, self.end_serial)
            )
        if self.range_state != "available":
            raise UserError(
                "Only ranges currently Available can be split (this range "
                "is %s)." % self.range_state
            )

        before_end = split_start - 1
        after_start = split_end + 1

        if before_end < self.start_number and after_start > self.end_number:
            self._set_range_state("consumed")
            return self

        new_lot = self.with_context(skip_stamp_range_check=True).copy({
            "name": "%s-%s" % (self._format_serial(split_start), self._format_serial(split_end)),
            "start_serial": self._format_serial(split_start),
            "end_serial": self._format_serial(split_end),
        })
        new_lot._set_range_state("consumed")

        if before_end >= self.start_number and after_start <= self.end_number:
            after_lot = self.with_context(skip_stamp_range_check=True).copy({
                "name": "%s-%s" % (self._format_serial(after_start), self.end_serial),
                "start_serial": self._format_serial(after_start),
                "end_serial": self.end_serial,
            })
            self.with_context(stamp_range_split=True).write({
                "end_serial": self._format_serial(before_end),
                "name": "%s-%s" % (self.start_serial, self._format_serial(before_end)),
            })
            self._move_quant_quantity(new_lot, split_end - split_start + 1)
            self._move_quant_quantity(after_lot, after_lot.range_quantity)
        elif before_end >= self.start_number:
            self.with_context(stamp_range_split=True).write({
                "end_serial": self._format_serial(before_end),
                "name": "%s-%s" % (self.start_serial, self._format_serial(before_end)),
            })
            self._move_quant_quantity(new_lot, split_end - split_start + 1)
        elif after_start <= self.end_number:
            self.with_context(stamp_range_split=True).write({
                "start_serial": self._format_serial(after_start),
                "name": "%s-%s" % (self._format_serial(after_start), self.end_serial),
            })
            self._move_quant_quantity(new_lot, split_end - split_start + 1)

        return new_lot

    def action_split_range(self, status_field, split_start, split_end, new_status, open_status, extra_vals=None):
        """Generic split operation used by stamps (and any other product
        with its own status field). status_field: name of the Selection
        field holding this product's status (e.g. 'stamp_status').
        open_status: which value of that field means 'still splittable'
        (e.g. 'in_stock')."""
        self.ensure_one()
        extra_vals = extra_vals or {}
        if split_start < self.start_number or split_end > self.end_number:
            raise UserError(
                "Requested range %s-%s is not fully contained within %s "
                "(%s-%s)." % (self._format_serial(split_start), self._format_serial(split_end),
                              self.name, self.start_serial, self.end_serial)
            )
        if self[status_field] != open_status:
            raise UserError(
                "Only ranges currently %s can be split (this range is %s)."
                % (open_status, self[status_field])
            )

        before_end = split_start - 1
        after_start = split_end + 1

        if before_end < self.start_number and after_start > self.end_number:
            self._set_status(status_field, new_status)
            if extra_vals:
                self.write(extra_vals)
            return self

        new_lot = self.with_context(skip_stamp_range_check=True).copy({
            "name": "%s-%s" % (self._format_serial(split_start), self._format_serial(split_end)),
            "start_serial": self._format_serial(split_start),
            "end_serial": self._format_serial(split_end),
            **extra_vals,
        })
        new_lot._set_status(status_field, new_status)

        if before_end >= self.start_number and after_start <= self.end_number:
            after_lot = self.with_context(skip_stamp_range_check=True).copy({
                "name": "%s-%s" % (self._format_serial(after_start), self.end_serial),
                "start_serial": self._format_serial(after_start),
                "end_serial": self.end_serial,
            })
            self.with_context(stamp_range_split=True).write({
                "end_serial": self._format_serial(before_end),
                "name": "%s-%s" % (self.start_serial, self._format_serial(before_end)),
            })
            self._move_quant_quantity(new_lot, split_end - split_start + 1)
            self._move_quant_quantity(after_lot, after_lot.range_quantity)
        elif before_end >= self.start_number:
            self.with_context(stamp_range_split=True).write({
                "end_serial": self._format_serial(before_end),
                "name": "%s-%s" % (self.start_serial, self._format_serial(before_end)),
            })
            self._move_quant_quantity(new_lot, split_end - split_start + 1)
        elif after_start <= self.end_number:
            self.with_context(stamp_range_split=True).write({
                "start_serial": self._format_serial(after_start),
                "name": "%s-%s" % (self._format_serial(after_start), self.end_serial),
            })
            self._move_quant_quantity(new_lot, split_end - split_start + 1)

        return new_lot
    
    def _move_quant_quantity(self, target_lot, quantity):
        self.ensure_one()
        Quant = self.env["stock.quant"]
        quants = Quant.search([("lot_id", "=", self.id), ("quantity", ">", 0)])
        remaining = quantity
        for quant in quants:
            take = min(remaining, quant.quantity)
            if take <= 0:
                continue
            quant.quantity -= take
            Quant.create({
                "product_id": quant.product_id.id,
                "location_id": quant.location_id.id,
                "lot_id": target_lot.id,
                "quantity": take,
            })
            remaining -= take
            if remaining <= 0:
                break

    def _check_no_range_overlap(self):
        for lot in self:
            if not lot.is_serial_range_tracked or not lot.serial_prefix:
                continue
            overlapping = self.search([
                ("id", "!=", lot.id),
                ("product_id", "=", lot.product_id.id),
                ("serial_prefix", "=", lot.serial_prefix),
                ("serial_digit_width", "=", lot.serial_digit_width),
                ("start_number", "<=", lot.end_number),
                ("end_number", ">=", lot.start_number),
            ])
            if overlapping:
                raise ValidationError(
                    "Serial range %s-%s overlaps existing range(s): %s"
                    % (lot.start_serial, lot.end_serial, ", ".join(overlapping.mapped("name")))
                )

    @api.model_create_multi
    def create(self, vals_list):
        lots = super().create(vals_list)
        if not self.env.context.get("skip_stamp_range_check"):
            for lot in lots.filtered("is_serial_range_tracked"):
                lot._check_no_range_overlap()
        return lots
    
    def write(self, vals):
        range_change = {"start_serial", "end_serial"} & set(vals)
        if range_change and not self.env.context.get("stamp_range_split"):
            for lot in self.filtered("is_serial_range_tracked"):
                if lot.quant_ids or self.env["stock.move.line"].search_count(
                        [("lot_id", "=", lot.id)]):
                    raise UserError(
                        "The serial range of %s cannot be changed: it already "
                        "has stock or transactions." % lot.name
                    )
        res = super().write(vals)
        if (range_change or "product_id" in vals) \
                and not self.env.context.get("skip_stamp_range_check"):
            self.filtered("is_serial_range_tracked")._check_no_range_overlap()
        return res