# Copyright 2026 Techno Brain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockInterwarehouseLot(models.Model):
    """
    Lot/Serial detail lines for an Inter-Warehouse Transfer line.
    Mirrors stock.adjustment.move.detail from tbip_inventory_base.

    When lot details are saved, the parent line's product_uom_qty is
    automatically updated to the sum of all detail quantities.
    """

    _name = "stock.interwarehouse.lot"
    _description = "Inter-Warehouse Transfer Lot/Serial Detail"

    # ── parent link ──────────────────────────────────────────────────────────

    transfer_line_id = fields.Many2one(
        "stock.interwarehouse.transfer.line",
        string="Transfer Line",
        required=True,
        ondelete="cascade",
        index=True,
    )

    # ── related / stored convenience fields ──────────────────────────────────

    transfer_id = fields.Many2one(
        related="transfer_line_id.transfer_id",
        store=True,
        string="Transfer",
    )
    company_id = fields.Many2one(
        related="transfer_line_id.transfer_id.company_id",
        store=True,
        string="Company",
    )
    transfer_state = fields.Selection(
        related="transfer_line_id.transfer_id.state",
        string="Transfer State",
    )

    # ── product ───────────────────────────────────────────────────────────────

    product_id = fields.Many2one(
        related="transfer_line_id.product_id",
        store=True,
        string="Product Variant",
    )
    product_tmpl_id = fields.Many2one(
        "product.template",
        string="Product",
        compute="_compute_product_tmpl_id",
        store=True,
        precompute=True,
        readonly=True,
    )
    tracking = fields.Selection(
        related="product_id.tracking",
        store=True,
        string="Tracking",
    )

    # ── lot / serial ─────────────────────────────────────────────────────────

    lot_id = fields.Many2one(
        "stock.lot",
        string="Lot/Serial",
        domain="[('product_id', '=', product_id)]",
        context="{'default_product_id': product_id}",
    )
    lot_name = fields.Char(string="New Lot/Serial")

    # ── quantity ─────────────────────────────────────────────────────────────

    quantity = fields.Float(
        string="Qty to Transfer",
        required=True,
        default=1.0,
        digits="Product Unit of Measure",
    )
    product_uom = fields.Many2one(
        related="transfer_line_id.product_uom",
        string="UoM",
    )
    current_lot_qty = fields.Float(
        string="Current Qty",
        compute="_compute_current_lot_qty",
        digits="Product Unit of Measure",
    )

    # ── COMPUTE ──────────────────────────────────────────────────────────────

    @api.depends("transfer_line_id.product_id")
    def _compute_product_tmpl_id(self):
        for rec in self:
            rec.product_tmpl_id = rec.transfer_line_id.product_id.product_tmpl_id

    @api.depends("lot_id", "product_id", "transfer_id.location_id")
    def _compute_current_lot_qty(self):
        Quant = self.env["stock.quant"]
        for rec in self:
            location = rec.transfer_id.location_id
            if rec.lot_id and location and rec.product_id:
                quants = Quant._gather(
                    rec.product_id, location, lot_id=rec.lot_id, strict=True
                )
                rec.current_lot_qty = sum(quants.mapped("quantity"))
            else:
                rec.current_lot_qty = 0.0

    # ── ONCHANGE ─────────────────────────────────────────────────────────────


    @api.onchange("lot_id")
    def _onchange_lot_id(self):
        """Pre-fill Qty to Transfer from available on-hand when lot is chosen."""
        if self.lot_id and self.transfer_id.location_id and self.product_id:
            Quant = self.env["stock.quant"]
            quants = Quant._gather(
                self.product_id,
                self.transfer_id.location_id,
                lot_id=self.lot_id,
                strict=True,
            )
            available = sum(quants.mapped("quantity"))
            if self.tracking == "serial":
                self.quantity = 1.0
            elif available > 0:
                self.quantity = available

    # ── CONSTRAINTS ──────────────────────────────────────────────────────────
    @api.constrains("quantity", "lot_id", "transfer_id")
    def _check_quantity_not_exceed_onhand(self):
        Quant = self.env["stock.quant"]
        for rec in self:
            if not rec.lot_id or not rec.transfer_id.location_id or not rec.product_id:
                continue
            quants = Quant._gather(
                rec.product_id,
                rec.transfer_id.location_id,
                lot_id=rec.lot_id,
                strict=True,
            )
            available = sum(quants.mapped("quantity"))
            if rec.quantity > available:
                raise ValidationError(
                    _(
                        "Quantity to transfer (%(qty)s) exceeds the available "
                        "on-hand quantity (%(available)s) for lot '%(lot)s' "
                        "of product '%(product)s' at the source location.",
                        qty=rec.quantity,
                        available=available,
                        lot=rec.lot_id.name,
                        product=rec.product_id.display_name,
                    )
                )

    @api.constrains("tracking", "quantity")
    def _check_serial_quantity(self):
        for rec in self:
            if rec.tracking == "serial" and rec.quantity not in (0.0, 1.0):
                raise ValidationError(
                    _(
                        "Serial-tracked products can only be transferred one "
                        "unit per serial number (product: %(product)s).",
                        product=rec.product_id.display_name,
                    )
                )

    @api.constrains("lot_id", "lot_name", "tracking")
    def _check_lot_required(self):
        for rec in self:
            if rec.tracking in ("lot", "serial") and not (
                rec.lot_id or rec.lot_name
            ):
                raise ValidationError(
                    _(
                        "Each detail row for a tracked product must have a "
                        "lot or serial number (product: %(product)s).",
                        product=rec.product_id.display_name,
                    )
                )

    # ── SYNC PARENT QTY ──────────────────────────────────────────────────────

    def _sync_parent_qty(self):
        """
        Recompute product_uom_qty on each affected transfer line
        as the sum of all its lot detail quantities.
        Called after create / write / unlink so the parent line
        always reflects what the popup saved.
        """
        lines = self.mapped("transfer_line_id")
        for line in lines:
            total = sum(line.lot_detail_ids.mapped("quantity"))
            if total > 0:
                # bypass the stock-move sync guard by writing directly;
                # _check_editable is not triggered because we're not
                # coming from a UI write on the line itself.
                line.write({"product_uom_qty": total})

    # ── CRUD (override to sync parent after every DB change) ─────────────────

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_parent_qty()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "quantity" in vals:
            self._sync_parent_qty()
        return res

    def unlink(self):
        lines = self.mapped("transfer_line_id")
        res = super().unlink()
        # After unlink self is gone; recompute for surviving details
        for line in lines:
            total = sum(line.lot_detail_ids.mapped("quantity"))
            if total > 0:
                line.write({"product_uom_qty": total})
        return res