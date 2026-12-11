# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError

class ChequeDetailsWizard(models.TransientModel):
    _name = 'cheque.details.wizard'
    _description = 'Update Cheque Details'

    payment_id = fields.Many2one('account.payment', required=True)

    # context values needed by the location domain
    segment1 = fields.Many2one("account.analytic.account")
    treasury_type = fields.Selection(
        selection="_selection_treasury_type",
    )

    location_id = fields.Many2one('stock.location', string="Treasury Location")
    cheque_book_id = fields.Many2one('cheque.book', string="Chequebook")
    cheque_leaf_id = fields.Many2one('cheque.leaf', string="Cheque Leaf Number")
    cheque_no = fields.Char(string="Cheque No")
    # cheque_management_id = fields.Many2one('cheque.management', string="Cheque Management")

    def _selection_treasury_type(self):
        return self.env['account.payment']._fields['treasury_type']._description_selection(self.env)

    @api.onchange('location_id')
    def _onchange_location_id(self):
        # drop a chequebook that no longer matches the chosen location
        if self.cheque_book_id and self.cheque_book_id.location_id != self.location_id:
            self.cheque_book_id = False
            self.cheque_leaf_id = False
            self.cheque_no = False

    @api.onchange('cheque_book_id')
    def _onchange_cheque_book_id(self):
        """Auto-pick the next unused cheque leaf when a book is chosen."""
        if not self.cheque_book_id:
            self.cheque_leaf_id = False
            return

        # leaves already taken by OTHER payments (ignore the one we're editing)
        used_leaf_ids = self.env['account.payment'].search([
            ('cheque_leaf_id', '!=', False),
            ('id', '!=', self.payment_id.id),
        ]).mapped('cheque_leaf_id').ids

        next_leaf = self.env['cheque.leaf'].search([
            ('cheque_book_id', '=', self.cheque_book_id.id),
            ('state', '=', 'draft'),
            ('id', 'not in', used_leaf_ids),
        ], order='cheque_number_int asc', limit=1)
        self.cheque_leaf_id = next_leaf

        return {'domain': {'cheque_leaf_id': [
            ('cheque_book_id', '=', self.cheque_book_id.id),
            ('state', '=', 'draft'),
            ('id', 'not in', used_leaf_ids),
        ]}}

    @api.onchange('cheque_leaf_id')
    def _onchange_cheque_leaf_id(self):
        """Fill cheque_no from the leaf — auto-picked OR manually chosen."""
        self.cheque_no = self.cheque_leaf_id.cheque_number if self.cheque_leaf_id else False

    # def action_confirm(self):
    #     self.ensure_one()
    #     self.payment_id.write({
    #         'location_id': self.location_id.id,
    #         'cheque_book_id': self.cheque_book_id.id,
    #         'cheque_leaf_id': self.cheque_leaf_id.id,
    #         'cheque_no': self.cheque_no,
    #         'payment_state':'issued',
    #         # 'cheque_management_id': self.cheque_management_id.id,
    #     })
    #     self.payment_id.cheque_issue()
    #     return {'type': 'ir.actions.act_window_close'}

    def action_confirm(self):
        self.ensure_one()
        if not (self.cheque_book_id and self.cheque_leaf_id and self.cheque_no):
            raise UserError(_(
                "Chequebook, Cheque Leaf Number and Cheque No are all required."
            ))
        leaf = self.cheque_leaf_id
        # re-verify the leaf wasn't taken by another payment since selection
        if leaf:
            clash = self.env['account.payment'].search_count([
                ('cheque_leaf_id', '=', leaf.id),
                ('id', '!=', self.payment_id.id),
            ])
            if clash:
                raise UserError(_("Cheque leaf %s was just used by another payment. "
                                "Please pick another.") % leaf.cheque_number)
        self.payment_id.write({
            'location_id': self.location_id.id,
            'cheque_book_id': self.cheque_book_id.id,
            'cheque_leaf_id': leaf.id,
            'cheque_no': self.cheque_no,
            'payment_state': 'issued',
        })
        self.payment_id.cheque_issue()
        return {'type': 'ir.actions.act_window_close'}