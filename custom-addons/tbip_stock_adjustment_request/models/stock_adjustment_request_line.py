# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class StockAdjustmentRequestLine(models.Model):
    _name = "stock.adjustment.request.line"
    _description = "Stock Adjustment Request Line"

    request_id = fields.Many2one(
        "stock.adjustment.request",
        string="Request",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        related="request_id.company_id", store=True, string="Company"
    )

    product_id = fields.Many2one(
        "product.product",
        string="Product",
        required=True,
        domain=[("is_storable", "=", True)],
    )
    uom_id = fields.Many2one(
        "uom.uom", string="UoM", related="product_id.uom_id", readonly=True
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Location",
        required=True,
        domain="[('usage', '=', 'internal')]",
    )

    current_qty = fields.Float(
        string="Current Qty",
        compute="_compute_current_qty",
        store=False,
        digits="Product Unit of Measure",
        help="On-hand quantity of this product at the selected location.",
    )

    adjustment_type = fields.Selection(
        [("increase", "Increase"), ("decrease", "Decrease")],
        string="Adjustment",
        required=True,
        default="decrease",
    )
    quantity = fields.Float(
        string="Adjust Qty",
        required=True,
        digits="Product Unit of Measure",
        help="Quantity to increase or decrease.",
    )
    resulting_qty = fields.Float(
        string="Resulting Qty",
        compute="_compute_resulting_qty",
        digits="Product Unit of Measure",
    )

    reason_id = fields.Many2one(
        "stock.adjustment.reason",
        string="Reason",
        required=True,
        ondelete="restrict",
    )
    reason_is_wastage = fields.Boolean(
        related="reason_id.is_wastage",
        string="Is Wastage Reason",
        store=True,
    )

    wastage_percent = fields.Float(
        string="Wastage Limit (%)",
        compute="_compute_wastage_percent",
        digits=(5, 2),
        help="Allowed wastage as a percentage of on-hand quantity, "
        "configured on the product.",
    )
    allowed_wastage_qty = fields.Float(
        string="Allowed Wastage",
        compute="_compute_allowed_wastage_qty",
        digits="Product Unit of Measure",
        help="Maximum quantity that may be written off as wastage without a "
        "written justification: on-hand qty x wastage percent. Rounded to the "
        "'Product Unit of Measure' decimal precision.",
    )
    exceeds_wastage_limit = fields.Boolean(
        string="Exceeds Wastage Limit",
        compute="_compute_exceeds_wastage_limit",
        store=False,
    )
    justification = fields.Html(
        string="Justification",
        help="Required when the adjustment exceeds the wastage limit.",
    )
    has_justification = fields.Boolean(
        string="Has Justification",
        compute="_compute_has_justification",
        copy=False,
    )

    @api.depends("product_id", "location_id")
    def _compute_current_qty(self):
        Quant = self.env["stock.quant"]
        for line in self:
            if line.product_id and line.location_id:
                quants = Quant._gather(line.product_id, line.location_id)
                line.current_qty = sum(quants.mapped("quantity"))
            else:
                line.current_qty = 0.0

    @api.depends("current_qty", "quantity", "adjustment_type")
    def _compute_resulting_qty(self):
        for line in self:
            if line.adjustment_type == "increase":
                line.resulting_qty = line.current_qty + line.quantity
            else:
                line.resulting_qty = line.current_qty - line.quantity

    @api.depends("product_id")
    def _compute_wastage_percent(self):
        for line in self:
            line.wastage_percent = (
                line.product_id.product_tmpl_id.wastage_percent or 0.0
            )

    @api.depends("current_qty", "wastage_percent")
    def _compute_allowed_wastage_qty(self):
        precision = self.env["decimal.precision"].precision_get(
            "Product Unit of Measure"
        )
        for line in self:
            line.allowed_wastage_qty = round(
                line.current_qty * line.wastage_percent / 100.0, precision
            )

    @api.depends(
        "reason_is_wastage", "quantity", "adjustment_type", "allowed_wastage_qty"
    )
    def _compute_exceeds_wastage_limit(self):
        for line in self:
            line.exceeds_wastage_limit = bool(
                line.adjustment_type == "decrease"
                and line.reason_is_wastage
                and line.wastage_percent
                and line.quantity > line.allowed_wastage_qty
            )

    @api.depends("justification")
    def _compute_has_justification(self):
        for line in self:
            text = (line.justification or "").strip()
            # Treat empty HTML wrappers (e.g. "<p><br></p>") as no content.
            stripped = (
                text.replace("<p>", "")
                .replace("</p>", "")
                .replace("<br>", "")
                .replace("<br/>", "")
                .replace("&nbsp;", "")
                .strip()
            )
            line.has_justification = bool(stripped)

    def action_open_justification_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Justification"),
            "res_model": "stock.adjustment.line.justification.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_line_id": self.id,
                "default_justification": self.justification,
                "default_readonly_mode": self.request_id.state != "draft",
            },
        }
