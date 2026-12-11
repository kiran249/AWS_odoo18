# models/stock_picking.py
# -*- coding: utf-8 -*-
from odoo import models, fields, api


class StockPicking(models.Model):
    _inherit = "stock.picking"

    cheque_book_count = fields.Integer(compute="_compute_cheque_book_count")
    is_cheque_completion = fields.Boolean(default=False, copy=False)
    has_cheque_lines = fields.Boolean(compute="_compute_has_cheque_lines", store=True)

    @api.depends("move_ids.product_id.is_cheque_product")
    def _compute_has_cheque_lines(self):
        for picking in self:
            picking.has_cheque_lines = any(picking.move_ids.mapped("product_id.is_cheque_product"))

    def _compute_cheque_book_count(self):
        Book = self.env["cheque.book"]
        for picking in self:
            picking.cheque_book_count = Book.search_count([("picking_id", "=", picking.id)])

    def action_view_cheque_books(self):
        self.ensure_one()
        books = self.env["cheque.book"].search([("picking_id", "=", self.id)])
        return {
            "type": "ir.actions.act_window",
            "name": "Cheque Books",
            "res_model": "cheque.book",
            "view_mode": "list,form",
            "domain": [("id", "in", books.ids)],
        }
    
    
    def button_validate(self):
        # Internal transfers AND both legs of an inter-warehouse transfer move
        # existing books; only a genuine receipt creates new ones.
        transfers = self.filtered(
            lambda p: p.picking_type_id.code == "internal" or p.interwarehouse_transfer_id
        )
        transfers.move_ids._check_cheque_books_match_quantity()
        result = super().button_validate()
        # Only once the picking is really done (not while a backorder or
        # confirmation wizard is open)
        self.filtered(
            lambda p: p.picking_type_id.code == "incoming"
            and not p.interwarehouse_transfer_id and p.state == "done"
        ).move_ids._create_cheque_books()
        for picking in transfers.filtered(lambda p: p.state == "done"):
            for move in picking.move_ids.filtered("is_cheque_product"):
                for book in move.cheque_book_ids:
                    old_location = book.location_id
                    if old_location == move.location_dest_id:
                        continue
                    book.write({"location_id": move.location_dest_id.id})
                    book.message_post(
                        body="Transferred from %s to %s via %s."
                        % (old_location.display_name, move.location_dest_id.display_name, picking.name)
                    )
        return result