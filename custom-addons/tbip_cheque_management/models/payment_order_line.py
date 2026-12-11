# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError

class PaymentOrderLine(models.Model):
    _inherit = 'payment.order.line'

    location_id = fields.Many2one(
        related='payment_request_id.location_id', string="Treasury Location", store=True)
    cheque_book_id = fields.Many2one(
        related='payment_request_id.cheque_book_id', string="Chequebook", store=True)
    cheque_leaf_id = fields.Many2one(
        related='payment_request_id.cheque_leaf_id', string="Cheque Leaf Number", store=True)
    # cheque_management_id = fields.Many2one(   
    #     related='payment_request_id.cheque_management_id', string="Cheque Management", store=True)
    cheque_no = fields.Char(related='payment_request_id.cheque_no', string="Cheque No", store=True,)

    def update_cheque_details(self):
        self.ensure_one()
        payment = self.payment_request_id
        return {
            'name': _('Update Cheque Details'),
            'type': 'ir.actions.act_window',
            'res_model': 'cheque.details.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_id': payment.id,
                'default_segment1': payment.segment1.id,
                'default_treasury_type': payment.treasury_type,
                'default_location_id': payment.location_id.id,
                'default_cheque_book_id': payment.cheque_book_id.id,
                'default_cheque_leaf_id': payment.cheque_leaf_id.id,
                # 'default_cheque_management_id': payment.cheque_management_id.id,
                'default_cheque_no': payment.cheque_no or '',
            },
        }