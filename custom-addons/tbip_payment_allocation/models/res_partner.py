# -*- encoding: utf-8 -*-
from ast import literal_eval
from odoo import api, fields, models, _
from odoo.osv import expression
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_round
 

class ResPartner(models.Model):
    _inherit = 'res.partner'

    
    def open_payment_matching_screen(self):
        # Open reconciliation view for customers/suppliers
        move_line_id = False
        company_id = self.env.company.id
        domain = [('partner_id', '=',self.id),('state', '=','posted'),('company_id', '=',company_id)]
        if self.customer_rank ==1:
            domain.append(('partner_type','=','customer'))
        else:
            domain.append(('partner_type','=','supplier'))
        move_line_list = []    
        account_payment_ids = self.env['account.payment'].search(domain)
        for data in account_payment_ids:
            for move_line in data.line_ids:
                if move_line.account_id.reconcile:
                    move_line_list.append(move_line.id)
                    break
        action_context = {'company_ids': [company_id],
                          'partner_ids': [self.id]}
        if move_line_id:
            action_context.update({'move_line_id': move_line_list})
        return {
            'type': 'ir.actions.client',
            'tag': 'manual_reconciliation_view',
            'context': action_context,
        }