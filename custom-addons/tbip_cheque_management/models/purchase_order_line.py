# models/purchase_order.py
# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    has_cheque_lines = fields.Boolean(compute="_compute_has_cheque_lines", store=True)

    @api.depends("order_line.product_id.is_cheque_product")
    def _compute_has_cheque_lines(self):
        for order in self:
            order.has_cheque_lines = any(order.order_line.mapped("product_id.is_cheque_product"))

    def button_confirm(self):
        self.order_line._check_cheque_line_complete()
        return super().button_confirm()


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    bank_account_id = fields.Many2one("res.partner.bank", string="Bank Account")
    cheque_bank_id = fields.Many2one(
        related="bank_account_id.bank_id", string="Bank", readonly=True,
    )
    is_cheque_product = fields.Boolean(related="product_id.is_cheque_product")
    leaves_per_booklet = fields.Integer(related="product_id.leaves_per_booklet", readonly=True)
    starting_cheque_number = fields.Integer(
        string="Starting Cheque Number",
        help="First cheque leaf number for this line. Booklets are "
             "numbered sequentially from here - e.g. 50 booklets of 25 "
             "leaves starting at 1001 covers 1001 to 2250.",
    )

    def _check_cheque_line_complete(self):
        for line in self.filtered("is_cheque_product"):
            if not line.bank_account_id:
                raise UserError(
                    "Bank Account is required on the Purchase Order line "
                    "for %s." % line.product_id.display_name
                )
            line.product_id._check_cheque_product_ready()

    def _prepare_stock_moves(self, picking):
        vals_list = super()._prepare_stock_moves(picking)
        for vals in vals_list:
            if self.is_cheque_product:
                vals["starting_cheque_number"] = self.starting_cheque_number
                vals["bank_account_id"] = self.bank_account_id.id
        return vals_list