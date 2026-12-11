# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import logging
_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    # name = fields.Char(string='Number', compute=False, required=True, readonly=False, copy=False, default='/')
    app_payment_no = fields.Char("App Pyament#")

    @api.onchange('partner_id')
    def onchange_partner(self):
        print("partner---------------------------")
        _logger.info('current name for receipt partner: %s.', self.name)
        if not self.name:
            self.name = '/'


    @api.onchange('posted_before', 'state', 'journal_id', 'date')
    def _onchange_journal_date(self):
        return

    
    def action_post(self):
        for rec in self:
            # if rec.state != 'draft':
            #     raise UserError(_("Only a draft payment can be posted."))
            if any(inv.state != 'posted' for inv in rec.reconciled_invoice_ids):
                raise ValidationError(_("The payment cannot be processed because the invoice is not open!"))
            
            if rec.name == '/':
                if rec.app_payment_no:
                    rec.name = rec.app_payment_no
                else:
                    journal = rec.journal_id
                    if rec.payment_type == 'transfer':
                        sequence_code = 'account.payment.transfer'
                    else:
                        if rec.payment_type == 'outbound':
                            if journal.payment_sequence_id:
                                rec.name = journal.payment_sequence_id._next()
                                continue
                        elif rec.payment_type == 'inbound':
                            if journal.receipt_sequence_id:
                                rec.name = journal.receipt_sequence_id._next()
                                continue
                        
                        if rec.partner_type == 'customer':
                            if rec.payment_type == 'inbound':
                                sequence_code = 'account.payment.customer.invoice'
                            if rec.payment_type == 'outbound':
                                sequence_code = 'account.payment.customer.refund'
                        if rec.partner_type == 'supplier':
                            if rec.payment_type == 'inbound':
                                sequence_code = 'account.payment.supplier.refund'
                            if rec.payment_type == 'outbound':
                                sequence_code = 'account.payment.supplier.invoice'
                    
                    rec.name = self.env['ir.sequence'].next_by_code(sequence_code, sequence_date=rec.date)
        
        res = super(AccountPayment, self).action_post()
        return res
