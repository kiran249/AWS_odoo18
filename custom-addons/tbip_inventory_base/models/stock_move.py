# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class StockMove(models.Model):
    _inherit = "stock.move"

    is_adjustment = fields.Boolean(
        related="picking_id.is_adjustment", store=True, string="Is Adjustment"
    )
    parent_adjustment_state = fields.Selection(
        related="picking_id.state",
        string="Approval Status",
    )

    # The single real location the user picks; the counterpart (virtual
    # inventory location) is filled automatically at apply time.
    adjustment_location_id = fields.Many2one(
        "stock.location",
        string="Location",
        domain="[('usage', '=', 'internal'), ('segment1', '=', parent.segment1)]",
    )
    adjustment_type = fields.Selection(
        [("increase", "Increase"), ("decrease", "Decrease")],
        string="Adjustment Type",
        default="decrease",
    )
    tracking = fields.Selection(
        related="product_id.tracking", string="Tracking", store=True
    )
    adjustment_detail_ids = fields.One2many(
        "stock.adjustment.move.detail",
        "move_id",
        string="Lot/Serial Details",
    )
    adjustment_qty = fields.Float(
        string="Quantity to Adjust",
        compute="_compute_adjustment_qty",
        inverse="_inverse_adjustment_qty",
        store=True,
        readonly=False,
        digits="Product Unit of Measure",
    )
    current_qty = fields.Float(
        string="Current Qty",
        compute="_compute_adjustment_current_qty",
        store=True,
        readonly=False,
        digits="Product Unit of Measure",
    )
    resulting_qty = fields.Float(
        string="Remaining Qty",
        compute="_compute_adjustment_resulting_qty",
        digits="Product Unit of Measure",
    )

    def _adjustment_counterpart_location(self):
        self.ensure_one()
        pt = self.picking_id.picking_type_id
        return (
            pt.adjustment_location_id
            or self.env.ref("stock.location_inventory", raise_if_not_found=False)
        )

    def _seed_move_adjustment_locations(self):
        """Fill the required real location_id / location_dest_id from the
        adjustment direction so the move can be saved before apply."""
        for move in self:
            if not move.is_adjustment or not move.adjustment_location_id:
                continue
            counterpart = move._adjustment_counterpart_location()
            real = move.adjustment_location_id
            if move.adjustment_type == "increase":
                move.location_id = counterpart
                move.location_dest_id = real
            else:
                move.location_id = real
                move.location_dest_id = counterpart

    @api.onchange("adjustment_location_id", "adjustment_type")
    def _onchange_adjustment_location(self):
        self._seed_move_adjustment_locations()

    @api.onchange("product_id")
    def _onchange_adjustment_product_name(self):
        for move in self:
            if move.is_adjustment and move.product_id and not move.name:
                move.name = move.product_id.display_name

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._seed_move_adjustment_vals(vals)
        moves = super().create(vals_list)
        moves._seed_move_adjustment_locations()
        return moves

    @api.model
    def _seed_move_adjustment_vals(self, vals):
        """Pre-create seeding of required location fields for adjustment
        moves, so super().create() doesn't fail the mandatory check."""
        picking_id = vals.get("picking_id")
        if not picking_id:
            return vals
        picking = self.env["stock.picking"].browse(picking_id)
        if not picking.picking_type_id.is_adjustment:
            return vals
        # Seed the required Description (name) from the product.
        if not vals.get("name"):
            product_id = vals.get("product_id")
            if product_id:
                product = self.env["product.product"].browse(product_id)
                vals["name"] = product.display_name or _("Stock Adjustment")
            else:
                vals["name"] = _("Stock Adjustment")
        counterpart = (
            picking.picking_type_id.adjustment_location_id
            or self.env.ref("stock.location_inventory", raise_if_not_found=False)
        )
        real_id = vals.get("adjustment_location_id")
        real = (
            self.env["stock.location"].browse(real_id)
            if real_id
            else picking.location_id
        )
        atype = vals.get("adjustment_type") or "decrease"
        if atype == "increase":
            vals.setdefault("location_id", counterpart.id if counterpart else False)
            vals.setdefault("location_dest_id", real.id if real else False)
        else:
            vals.setdefault("location_id", real.id if real else False)
            vals.setdefault(
                "location_dest_id", counterpart.id if counterpart else False
            )
        return vals

    reason_id = fields.Many2one(
        "stock.adjustment.reason",
        string="Reason",
    )
    reason_is_wastage = fields.Boolean(
        related="reason_id.is_wastage",
        string="Is Wastage Reason",
        store=True,
    )

    wastage_percent = fields.Float(
        string="Wastage Limit (%)",
        compute="_compute_adjustment_wastage_percent",
        digits=(5, 2),
    )
    allowed_wastage_qty = fields.Float(
        string="Allowed Wastage",
        compute="_compute_adjustment_allowed_wastage_qty",
        digits="Product Unit of Measure",
    )
    exceeds_wastage_limit = fields.Boolean(
        compute="_compute_adjustment_exceeds_wastage_limit",
    )
    justification = fields.Html(string="Justification")
    has_justification = fields.Boolean(
        compute="_compute_adjustment_has_justification",
    )

    @api.depends("adjustment_detail_ids.quantity", "tracking")
    def _compute_adjustment_qty(self):
        for move in self:
            if move.tracking in ("lot", "serial"):
                move.adjustment_qty = sum(
                    move.adjustment_detail_ids.mapped("quantity")
                )
            else:
                move.adjustment_qty = move.adjustment_qty or 0.0

    def _inverse_adjustment_qty(self):
        for move in self:
            if move.tracking in ("lot", "serial"):
                move.adjustment_qty = sum(
                    move.adjustment_detail_ids.mapped("quantity")
                )

    @api.depends("product_id", "adjustment_location_id")
    def _compute_adjustment_current_qty(self):
        Quant = self.env["stock.quant"]
        for move in self:
            # Freeze the on-hand snapshot once the adjustment leaves draft,
            # so it reflects the balance at request time, not after posting.
            if move.picking_id.state and move.picking_id.state != "draft":
                continue
            if move.product_id and move.adjustment_location_id:
                quants = Quant._gather(
                    move.product_id, move.adjustment_location_id
                )
                move.current_qty = sum(quants.mapped("quantity"))
            else:
                move.current_qty = 0.0

    @api.depends("current_qty", "adjustment_qty", "adjustment_type")
    def _compute_adjustment_resulting_qty(self):
        for move in self:
            if move.adjustment_type == "increase":
                move.resulting_qty = move.current_qty + move.adjustment_qty
            else:
                move.resulting_qty = move.current_qty - move.adjustment_qty

    @api.depends("product_id", "reason_id.is_wastage")
    def _compute_adjustment_wastage_percent(self):
        for move in self:
            move.wastage_percent = (
                move.product_id.product_tmpl_id.wastage_percent or 0.0
                if move.product_id and move.reason_id.is_wastage
                else 0.0
            )

    @api.depends("current_qty", "wastage_percent", "reason_id.is_wastage")
    def _compute_adjustment_allowed_wastage_qty(self):
        for move in self:
            move.allowed_wastage_qty = (
                move.current_qty * move.wastage_percent / 100.0
                if move.reason_id.is_wastage
                else 0.0
            )

    @api.depends(
        "reason_is_wastage",
        "adjustment_qty",
        "adjustment_type",
        "allowed_wastage_qty",
    )
    def _compute_adjustment_exceeds_wastage_limit(self):
        for move in self:
            move.exceeds_wastage_limit = bool(
                move.adjustment_type == "decrease"
                and move.reason_is_wastage
                and move.wastage_percent
                and move.adjustment_qty > move.allowed_wastage_qty
            )

    @api.depends("justification")
    def _compute_adjustment_has_justification(self):
        for move in self:
            text = (move.justification or "").strip()
            stripped = (
                text.replace("<p>", "")
                .replace("</p>", "")
                .replace("<br>", "")
                .replace("<br/>", "")
                .replace("&nbsp;", "")
                .strip()
            )
            move.has_justification = bool(stripped)

    def _set_adjustment_done_quantity(self):
        """Set the done quantity on the move's lines. Assumes _action_assign
        has run. Lot/serial detail rows create one line per lot."""
        MoveLine = self.env["stock.move.line"]
        for move in self:
            qty = move.adjustment_qty
            tracking = move.product_id.tracking
            if tracking in ("lot", "serial") and move.adjustment_detail_ids:
                move.move_line_ids.unlink()
                for detail in move.adjustment_detail_ids:
                    lot = detail.lot_id
                    if not lot and detail.lot_name:
                        lot = self.env["stock.lot"].create(
                            {
                                "name": detail.lot_name,
                                "product_id": move.product_id.id,
                                "company_id": move.company_id.id,
                            }
                        )
                    MoveLine.create(
                        {
                            "move_id": move.id,
                            "picking_id": move.picking_id.id,
                            "product_id": move.product_id.id,
                            "product_uom_id": move.product_uom.id,
                            "location_id": move.location_id.id,
                            "location_dest_id": move.location_dest_id.id,
                            "lot_id": lot.id if lot else False,
                            "quantity": detail.quantity,
                            "reference": move.picking_id.name,
                        }
                    )
            else:
                if move.move_line_ids:
                    # Put the full adjustment qty on the first line, zero others.
                    move.move_line_ids[0].quantity = qty
                    for extra in move.move_line_ids[1:]:
                        extra.quantity = 0.0
                else:
                    # No line was created by assign (e.g. nothing to reserve
                    # on an increase, or decrease with no reservation): make one.
                    MoveLine.create(
                        {
                            "move_id": move.id,
                            "picking_id": move.picking_id.id,
                            "product_id": move.product_id.id,
                            "product_uom_id": move.product_uom.id,
                            "location_id": move.location_id.id,
                            "location_dest_id": move.location_dest_id.id,
                            "quantity": qty,
                            "reference": move.picking_id.name,
                        }
                    )
            move.picked = True
        return True

    def action_open_adjustment_justification(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Justification"),
            "res_model": "stock.adjustment.justification.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_move_id": self.id,
                "default_justification": self.justification,
                "default_readonly_mode": self.picking_id.state
                != "draft",
            },
        }

    def action_open_adjustment_lot_details(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Lot/Serial Details"),
            "res_model": "stock.move",
            "res_id": self.id,
            "view_mode": "form",
            "view_id": self.env.ref(
                "tbip_inventory_base.view_adjustment_move_detail_form"
            ).id,
            "target": "new",
        }
