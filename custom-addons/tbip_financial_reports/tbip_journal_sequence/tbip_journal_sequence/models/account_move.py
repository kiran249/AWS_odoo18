# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
# from odoo.tools import float_compare, date_utils, email_split
from odoo.tools.misc import formatLang, format_date, get_lang

from datetime import date, timedelta
from collections import defaultdict
import logging
_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    app_invoice_no = fields.Char('App Invoice#')

    # @api.onchange('journal_id')
    # def onchange_payment_journal(self):
    #     if not self.name:
    #         self.name = '/'
            
    def _inverse_name(self):
        pass
    
    @api.depends('posted_before', 'state', 'journal_id', 'date', 'move_type')
    def _compute_name(self):
        for rec in self:
            if not rec.name:
                rec.name = '/'



    def _get_sequence(self):
        ''' Return the sequence to be used during the post of the current move.
        :return: An ir.sequence record or False.
        '''
        self.ensure_one()

        journal = self.journal_id
        if self.move_type in (
                'entry', 'out_invoice', 'in_invoice', 'out_receipt', 'in_receipt') or not journal.refund_sequence:
            return journal.sequence_id
        if not journal.refund_sequence_id:
            return
        return journal.refund_sequence_id


    def _post(self, soft=True):
        """Post/Validate the documents.

        Posting the documents will give it a number, and check that the document is
        complete (some fields might not be required if not posted but are required
        otherwise).
        If the journal is locked with a hash table, it will be impossible to change
        some fields afterwards.

        :param soft (bool): if True, future documents are not immediately posted,
            but are set to be auto posted automatically at the set accounting date.
            Nothing will be performed on those documents before the accounting date.
        :return Model<account.move>: the documents that have been posted
        """
        if soft:
            future_moves = self.filtered(lambda move: move.date > fields.Date.context_today(self))
            future_moves.auto_post = True
            for move in future_moves:
                msg = _('This move will be posted at the accounting date: %(date)s',
                        date=format_date(self.env, move.date))
                move.message_post(body=msg)
            to_post = self - future_moves
        else:
            to_post = self

        # `user_has_group` won't be bypassed by `sudo()` since it doesn't change the user anymore.
        if not self.env.su and not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(_("You don't have the access rights to post an invoice."))
        for move in to_post:
            if move.name == '/':
                if move.app_invoice_no and move.move_type != 'out_refund':
                    move.name = move.app_invoice_no
                    # to_post['name'] = move.app_invoice_no
                else:
                    # Get the journal's sequence.
                    sequence = move._get_sequence()
                    if not sequence:
                        raise UserError(_('Please define a sequence on your journal.'))

                    # Consume a new number.
                    move.name = sequence.with_context(ir_sequence_date=move.date).next_by_id()

        return super(AccountMove, self)._post(soft=soft)


