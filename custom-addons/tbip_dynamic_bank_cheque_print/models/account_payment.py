from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    allowed_cheque_book_ids = fields.Many2many(
        'cheque.book', compute='_compute_allowed_cheque_book_ids', string='Allowed Chequebooks')
    # tbip filters (location + approved) + the journal's Cheque Bank Account
    cheque_book_id = fields.Many2one(domain="[('id', 'in', allowed_cheque_book_ids)]")
    cheque_print_allowed = fields.Boolean(compute='_compute_cheque_print_allowed')

    def _get_payment_order_lines(self):
        """Payment order lines (tbip_payment_processing) that point to these payments."""
        Line = self.env['payment.order.line']
        for fname in ('payment_request_id', 'payment_id'):
            field = Line._fields.get(fname)
            if field and field.type == 'many2one' and field.comodel_name == 'account.payment':
                return Line.search([(fname, 'in', self.ids)])
        return Line

    def _compute_cheque_print_allowed(self):
        """Payment form button: payment Approved and its payment order line Issued."""
        issued_payments = self.env['account.payment']
        if self.ids:
            for line in self._get_payment_order_lines().filtered(lambda l: l.payment_state == 'issued'):
                issued_payments |= line._get_cheque_payment()
        for payment in self:
            payment.cheque_print_allowed = bool(
                payment.state == 'approved'
                and payment in issued_payments
                and payment.cheque_leaf_id
                and payment.payment_type != 'inbound'
            )

    @api.depends('location_id', 'journal_id', 'journal_id.cheque_bank_account_id')
    def _compute_allowed_cheque_book_ids(self):
        Book = self.env['cheque.book']
        for payment in self:
            if not payment.location_id:
                payment.allowed_cheque_book_ids = Book
                continue
            domain = [('location_id', '=', payment.location_id.id), ('state', '=', 'approved')]
            bank_account = payment.journal_id.cheque_bank_account_id
            if bank_account:
                domain.append(('bank_account_id', '=', bank_account.id))
            payment.allowed_cheque_book_ids = Book.search(domain)

    @api.onchange('journal_id')
    def _onchange_journal_reset_cheque_book(self):
        bank_account = self.journal_id.cheque_bank_account_id
        if self.cheque_book_id and bank_account and self.cheque_book_id.bank_account_id != bank_account:
            self.cheque_book_id = False
            self.cheque_leaf_id = False

    @api.constrains('cheque_book_id', 'journal_id')
    def _check_cheque_book_journal_bank(self):
        for payment in self:
            payment._check_cheque_book_matches_journal(ValidationError)

    def _check_cheque_book_matches_journal(self, error_class=UserError):
        """The chequebook must belong to the journal's Cheque Bank Account."""
        for payment in self:
            payment._check_book_matches_journal(payment.cheque_book_id, error_class)

    def _check_book_matches_journal(self, book, error_class=UserError):
        self.ensure_one()
        bank_account = self.journal_id.cheque_bank_account_id
        if book and bank_account and book.bank_account_id != bank_account:
            raise error_class(_(
                "Chequebook %(book)s belongs to bank account %(book_bank)s, "
                "but journal %(journal)s is linked to %(journal_bank)s.",
                book=book.display_name,
                book_bank=book.bank_account_id.display_name,
                journal=self.journal_id.display_name,
                journal_bank=bank_account.display_name,
            ))

    def _get_cheque_print_leaf(self):
        """Leaf to print: the one chosen on the payment order line (passed in the
        context), otherwise the payment's own Cheque Leaf."""
        self.ensure_one()
        leaf_id = self.env.context.get('cheque_print_leaf_id')
        if leaf_id:
            return self.env['cheque.leaf'].browse(leaf_id).exists()
        return self.cheque_leaf_id

    def get_cheque_design(self):
        self.ensure_one()
        return self.journal_id.cheque_design_id

    def action_open_cheque_wizard(self):
        self.ensure_one()
        design = self.get_cheque_design()
        if not design:
            raise UserError(_(
                "Journal %(journal)s has no cheque design.\n\n"
                "Open the journal, go to the 'Cheque Design' tab and create or select a design.",
                journal=self.journal_id.display_name,
            ))
        leaf = self._get_cheque_print_leaf()
        if not leaf:
            raise UserError(_("Select a Cheque Leaf before printing."))
        book = leaf.cheque_book_id or self.cheque_book_id
        # also catches payments saved before the journal's bank account was changed
        self._check_book_matches_journal(book)
        bank_account = book.bank_account_id
        return {
            'name': _("Advance Print Cheque"),
            'type': 'ir.actions.act_window',
            'res_model': 'cheque.print',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_id': self.id,
                'default_bank_cheque_id': design.id,
                'default_cheque_leaf_id': leaf.id,
                'default_payment_order_line_id': self.env.context.get('cheque_print_order_line_id', False),
                'default_cheque_leaf_no': leaf.cheque_number or self.cheque_no or '',
                'default_pay_to': self.partner_id.name or '',
                'default_amount': self.amount,
                'default_currency_id': self.currency_id.id,
                'default_date_on_cheque': fields.Date.to_string(self.date) if self.date else False,
                'default_account_number': bank_account.acc_number or '',
            },
        }