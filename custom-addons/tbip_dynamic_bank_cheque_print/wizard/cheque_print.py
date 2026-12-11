from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ChequePrint(models.TransientModel):
    _name = 'cheque.print'
    _description = 'Print Cheque'

    payment_id = fields.Many2one('account.payment', string='Payment')
    payment_order_line_id = fields.Many2one('payment.order.line', string='Payment Order Line')
    bank_cheque_id = fields.Many2one('bank.cheque', string='Cheque Design', required=True)
    cheque_leaf_no = fields.Char(string='Cheque Leaf Number')
    cheque_size = fields.Char(string='Cheque Size', compute='_compute_cheque_size')

    pay_to = fields.Char(string='Pay To')
    date_on_cheque = fields.Date(string='Date on Cheque')
    currency_id = fields.Many2one('res.currency', string='Currency')
    amount = fields.Monetary(string='Amount', currency_field='currency_id')
    account_number = fields.Char(
        string='Account Number',
        help="Account number of the chequebook's bank account (the account the cheque is drawn on).")
    print_a_c_label = fields.Boolean(string='A/C Pay Label')
    print_currency = fields.Boolean(string="Add 'Only' to Amount in Words", default=True)

    amt_2_words = fields.Char(string='Amount in Words', compute='_compute_amount_words')
    amount_in_words = fields.Char(string='Amount in Words (Line 1)', compute='_compute_amount_words')
    amount_in_words_2 = fields.Char(string='Amount in Words (Line 2)', compute='_compute_amount_words')

    show_preview = fields.Boolean()
    report_preview = fields.Html(sanitize=False, readonly=True)

    @api.depends('bank_cheque_id.cheque_width_mm', 'bank_cheque_id.cheque_height_mm')
    def _compute_cheque_size(self):
        for wiz in self:
            design = wiz.bank_cheque_id
            wiz.cheque_size = '%s x %s mm' % (design.cheque_width_mm, design.cheque_height_mm) if design else ''

    @api.depends('amount', 'currency_id', 'print_currency', 'bank_cheque_id.words_line1_chars')
    def _compute_amount_words(self):
        for wiz in self:
            if not (wiz.amount and wiz.currency_id):
                wiz.amt_2_words = wiz.amount_in_words = wiz.amount_in_words_2 = ''
                continue
            text = wiz.currency_id.amount_to_text(wiz.amount).replace(',', '').title()
            if wiz.print_currency:
                text += ' Only'
            limit = wiz.bank_cheque_id.words_line1_chars or 60
            line1, line2 = [], []
            for word in text.split():
                if not line2 and len(' '.join(line1 + [word])) <= limit:
                    line1.append(word)
                else:
                    line2.append(word)
            wiz.amt_2_words = text
            wiz.amount_in_words = ' '.join(line1)
            wiz.amount_in_words_2 = ' '.join(line2)

    def get_print_values(self):
        """Values placed on the cheque, keyed like cheque.attribute.attribute_name."""
        self.ensure_one()
        return {
            'cheque_date': self.bank_cheque_id.format_cheque_date(self.date_on_cheque),
            'pay_to': self.pay_to or '',
            'amount_words1': self.amount_in_words or '',
            'amount_words2': self.amount_in_words_2 or '',
            'amount_box': '{:,.2f}/-'.format(self.amount) if self.amount else '',
            'account_number': self.account_number or '',
            'a_c_label': self.print_a_c_label,
        }

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'name': _("Advance Print Cheque"),
        }

    def action_print_preview(self):
        self.ensure_one()
        self.write({
            'show_preview': True,
            'report_preview': self.bank_cheque_id._render_cheque(self.get_print_values(), show_background=True),
        })
        return self._reopen()

    def action_hide_preview(self):
        self.ensure_one()
        self.show_preview = False
        return self._reopen()

    def action_print_cheque(self):
        self.ensure_one()
        if not self.bank_cheque_id:
            raise UserError(_("Select a Cheque Design."))
        if self.payment_id:
            self.payment_id._check_cheque_book_matches_journal()
        self._mark_cheque_printed()
        return self.env.ref('tbip_dynamic_bank_cheque_print.action_report_cheque_print').report_action(self)

    def _mark_cheque_printed(self):
        """Only records that the cheque was printed; nothing else changes."""
        self.ensure_one()
        lines = self.payment_order_line_id
        if not lines and self.payment_id:
            # printed from the payment form: mark its issued payment order line(s)
            Line = self.env['payment.order.line']
            fname = 'payment_request_id' if 'payment_request_id' in Line._fields else 'payment_id'
            lines = Line.search([(fname, '=', self.payment_id.id), ('payment_state', '=', 'issued')])
        if lines:
            lines.sudo().write({'cheque_print_status': 'printed'})