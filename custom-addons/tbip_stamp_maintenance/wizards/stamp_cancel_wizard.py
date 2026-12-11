# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.stock_lot import SERIAL_RE


class StampCancelWizard(models.TransientModel):
    """Cancel in-stock stamps (damaged, misprinted, lost, withdrawn):
    the serials are split off with status Cancelled and written off from
    stock with a scrap, which is the audit record."""
    _name = "stamp.cancel.wizard"
    _description = "Cancel Stamps"

    lot_id = fields.Many2one("stock.lot", string="Stamp Range", required=True, readonly=True)
    product_id = fields.Many2one(related="lot_id.product_id")
    location_id = fields.Many2one("stock.location", string="Location", readonly=True)
    start_serial = fields.Char(string="From Serial", required=True)
    end_serial = fields.Char(string="To Serial", required=True)
    quantity = fields.Integer(compute="_compute_quantity")
    reason = fields.Selection(
        [
            ("damaged", "Damaged / Misprinted"),
            ("lost", "Lost / Stolen"),
            ("withdrawn", "Withdrawn / Obsolete"),
            ("other", "Other"),
        ],
        string="Reason", required=True,
    )
    details = fields.Text(string="Details")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        lot = self.env["stock.lot"].browse(res.get("lot_id") or self.env.context.get("default_lot_id"))
        if lot:
            res.setdefault("start_serial", lot.start_serial)
            res.setdefault("end_serial", lot.end_serial)
            res["location_id"] = lot._stamp_holding_location().id
        return res

    @api.depends("start_serial", "end_serial")
    def _compute_quantity(self):
        for wiz in self:
            start = SERIAL_RE.match(wiz.start_serial or "")
            end = SERIAL_RE.match(wiz.end_serial or "")
            if start and end and start.group(1) == end.group(1):
                wiz.quantity = max(int(end.group(2)) - int(start.group(2)) + 1, 0)
            else:
                wiz.quantity = 0

    def _parse_range(self):
        self.ensure_one()
        lot = self.lot_id
        start = SERIAL_RE.match((self.start_serial or "").strip())
        end = SERIAL_RE.match((self.end_serial or "").strip())
        if not (start and end):
            raise UserError("Enter valid From / To serials.")
        for match in (start, end):
            if match.group(1) != lot.serial_prefix or len(match.group(2)) != lot.serial_digit_width:
                raise UserError(
                    "Serials must use the same format as the range (%s to %s)."
                    % (lot.start_serial, lot.end_serial))
        start_no, end_no = int(start.group(2)), int(end.group(2))
        if start_no > end_no or start_no < lot.start_number or end_no > lot.end_number:
            raise UserError(
                "%s to %s is not inside the range %s to %s."
                % (self.start_serial, self.end_serial, lot.start_serial, lot.end_serial))
        return start_no, end_no

    def action_confirm(self):
        self.ensure_one()
        lot = self.lot_id
        if lot.stamp_status != "in_stock":
            raise UserError("Only stamps that are In Stock can be cancelled.")
        if self.reason == "other" and not self.details:
            raise UserError("Enter the details when the reason is Other.")
        location = lot._stamp_holding_location()
        if not location:
            raise UserError("Range %s has no stock to cancel." % lot.name)
        start_no, end_no = self._parse_range()
        quantity = end_no - start_no + 1
        cancelled_lot = lot.action_split_range(
            "stamp_status", start_no, end_no, "cancelled", "in_stock")
        reason_label = dict(self._fields["reason"].selection)[self.reason]
        scrap = self.env["stock.scrap"].create({
            "product_id": cancelled_lot.product_id.id,
            "product_uom_id": cancelled_lot.product_id.uom_id.id,
            "lot_id": cancelled_lot.id,
            "scrap_qty": quantity,
            "location_id": location.id,
            "company_id": cancelled_lot.company_id.id or self.env.company.id,
            "origin": "Stamp cancellation: %s" % reason_label,
        })
        result = scrap.action_validate()
        if isinstance(result, dict):
            raise UserError(
                "Not enough stock of %s at %s to cancel %s stamps."
                % (cancelled_lot.name, location.display_name, quantity))
        cancelled_lot.message_post(body="Stamps cancelled: %s to %s (%s). Reason: %s%s. Scrap: %s." % (
            self.start_serial, self.end_serial, quantity, reason_label,
            (" - %s" % self.details) if self.details else "", scrap.name))
        return {"type": "ir.actions.act_window_close"}