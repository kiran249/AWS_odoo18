# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StampReceiptLog(models.Model):
    _name = "stamp.receipt.log"
    _description = "Stamp Receipt Log"
    _order = "received_on desc, id desc"
    _rec_name = "procurement_reference"

    procurement_reference = fields.Char(
        string="Manifest / Delivery Reference", required=True, index=True, readonly=True)
    source_document = fields.Char(string="Source Document (PO)", readonly=True)
    picking_id = fields.Many2one("stock.picking", ondelete="cascade", readonly=True)
    received_date = fields.Date(required=True, default=fields.Date.context_today, readonly=True)
    received_on = fields.Datetime(
        string="Received On", default=fields.Datetime.now, readonly=True)
    user_id = fields.Many2one(
        "res.users", string="Received By", default=lambda self: self.env.user,
        readonly=True)
    currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id,
        readonly=True)
    line_ids = fields.One2many("stamp.receipt.log.line", "log_id", string="Stamps Received")
    total_quantity = fields.Float(
        string="Total Stamps", compute="_compute_totals", store=True)
    total_value = fields.Monetary(
        string="Total Value", compute="_compute_totals", store=True,
        currency_field="currency_id")

    _sql_constraints = [
        ("procurement_reference_unique", "unique(procurement_reference)",
         "This procurement reference has already been imported."),
    ]

    @api.depends("line_ids.quantity", "line_ids.value")
    def _compute_totals(self):
        for log in self:
            log.total_quantity = sum(log.line_ids.mapped("quantity"))
            log.total_value = sum(log.line_ids.mapped("value"))


class StampReceiptLogLine(models.Model):
    _name = "stamp.receipt.log.line"
    _description = "Stamp Receipt Log Line"

    log_id = fields.Many2one(
        "stamp.receipt.log", required=True, ondelete="cascade", index=True)
    product_id = fields.Many2one("product.product", string="Denomination")
    lot_id = fields.Many2one("stock.lot", string="Range")
    start_serial = fields.Char(string="Start Serial")
    end_serial = fields.Char(string="End Serial")
    quantity = fields.Float(string="Quantity")
    denomination_value = fields.Float(string="Face Value", digits="Product Price")
    currency_id = fields.Many2one(related="log_id.currency_id")
    value = fields.Monetary(
        string="Value", compute="_compute_value", store=True,
        currency_field="currency_id")

    @api.depends("quantity", "denomination_value")
    def _compute_value(self):
        for line in self:
            line.value = line.quantity * line.denomination_value