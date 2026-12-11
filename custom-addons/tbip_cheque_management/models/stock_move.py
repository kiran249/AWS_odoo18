# models/stock_move.py
# -*- coding: utf-8 -*-
from odoo import fields, models, api
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    is_cheque_product = fields.Boolean(related="product_id.is_cheque_product")
    bank_account_id = fields.Many2one("res.partner.bank", string="Bank Account")
    starting_cheque_number = fields.Integer(string="Starting Cheque Number")
    cheque_books_created = fields.Boolean(
        default=False, copy=False,
        help="Prevents creating duplicate cheque books if this move is "
             "validated more than once (e.g. via a backorder correction).",
    )
    cheque_book_ids = fields.Many2many(
        "cheque.book", string="Cheque Books",
        domain="[('product_id', '=', product_id), ('state', '=', 'approved'), "
               "('location_id', '=', location_id)]",
    )

    def _prepare_merge_moves_distinct_fields(self):
        """Moves of the same product carrying different books must stay
        separate, otherwise Odoo merges them and one set of books is lost."""
        distinct_fields = super()._prepare_merge_moves_distinct_fields()
        return distinct_fields + ["cheque_book_ids"]
    
    @api.onchange("cheque_book_ids")
    def _onchange_cheque_book_ids_set_qty(self):
        for move in self:
            if move.is_cheque_product:
                move.product_uom_qty = len(move.cheque_book_ids)

    def _check_cheque_books_match_quantity(self):
        for move in self.filtered("is_cheque_product"):
            if len(move.cheque_book_ids) != move.product_uom_qty:
                raise UserError(
                    "%s: quantity (%s) doesn't match the number of "
                    "selected Cheque Books (%s)."
                    % (move.product_id.display_name, move.product_uom_qty, len(move.cheque_book_ids))
                )

    def _create_cheque_books(self):
        Book = self.env["cheque.book"]
        for move in self.filtered(
                lambda m: m.is_cheque_product and not m.cheque_books_created
                and not m.cheque_book_ids
            ):
            bank_account = move.bank_account_id or move.purchase_line_id.bank_account_id
            if not bank_account:
                raise UserError(
                    "Bank Account is required on the Purchase Order line "
                    "for %s." % move.product_id.display_name
                )
            move.product_id._check_cheque_product_ready()
            leaves_per_booklet = move.product_id.leaves_per_booklet
            existing_book_count = Book.search_count([
                ("product_id", "=", move.product_id.id),
            ])
            booklet_count = int(move.quantity or move.product_uom_qty)
            for i in range(booklet_count):
                book_number = existing_book_count + i + 1
                Book.create({
                    "name": "%s - Check Book %s" % (move.product_id.display_name, book_number),
                    "product_id": move.product_id.id,
                    "bank_account_id": bank_account.id,
                    "location_id": move.location_dest_id.id,
                    "source_location_id": move.location_dest_id.id,
                    "expected_leaf_count": leaves_per_booklet,
                    "picking_id": move.picking_id.id,
                })
            move.cheque_books_created = True