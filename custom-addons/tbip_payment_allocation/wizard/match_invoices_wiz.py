# -*- encoding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression
from odoo.tools import float_compare, float_is_zero

class MatchInvoicesWiz(models.TransientModel):
    _name = 'match.invoices.wiz'
    _description = 'Invoice Matching From Credit Note'

    @api.model
    def default_get(self, fields):
        res = super(MatchInvoicesWiz, self).default_get(fields)
        lines = []
        lines2 = []
        list = []
        move_line_pool = self.env['account.move.line']
        if self._context['active_model'] == 'account.move':
            active_record = self.env[self._context['active_model']].browse([self._context['active_id']])
            lines_t = self.env['account.move.line'].search([('credit_note_id','=',active_record.id)])
            for data in lines_t:
                if data.move_id.id not in list:
                    list.append(data.move_id.id)
            partner_id = active_record.partner_id.id
            account = active_record.partner_id.property_account_receivable_id
        else:
            active_record = self.env[self._context['active_model']].browse([self._context['active_id']])
            partner_id = active_record.id
            account = active_record.property_account_receivable_id
        domain = [
                    ('reconciled', '=', False),
                    ('account_id', '=', account.id),
                    ('move_id.state', '=', 'posted'),
            ]
        domain = expression.AND([domain, [('balance', '!=', 0.0)]])
        if partner_id:
            domain = expression.AND([domain, [('partner_id', '=', partner_id)]])
            
        # filter on account.move.line having the same company as the given account
        domain = expression.AND([domain, [('company_id', '=', account.company_id.id)]])
        domain.append(('move_id.state','=','posted'))
        domain.append(('full_reconcile_id','=',False))
        if self._context['active_model'] == 'account.move':
            domain.append(('move_id','in',list))
        move_lines = move_line_pool.search(domain, order="date_maturity asc, id asc")
        if self._context['active_model'] == 'account.move':
            del domain[-1]
            domain.append(('move_id','=',active_record.id))
            
        move_lines_2 = move_line_pool.search(domain, order="date_maturity asc, id asc")
        credit = True
        debit = False
        if move_lines:
            for data in move_lines:
                
                credit_note_value = 0.00
                if self._context['active_model'] == 'account.move':
                    credit_note_value = data.move_id.credit_note_value or 0.00
                
                if (credit and data.debit != 0.00) or (debit and data.credit != 0.00):
                    lines.append((0, 0, {
                                         'move_id':data.move_id.id or False,
                                         'move_line_id':data.id or False,
                                         'account_id': data.account_id.id,
                                         'label':data.name,
                                         'date': data.date,
                                         'due_date': data.date_maturity,
                                         'org_amount': abs(data.debit - data.credit),
                                         'balance_amount': abs(data.amount_residual),
                                         'all_amount':credit_note_value or 0.00
                                         }))
        if move_lines_2:
            for data in move_lines_2:
                if (credit and data.debit != 0.00) or (debit and data.credit != 0.00):
                    print("Test")
                else:
                    lines2.append((0, 0, {
                                         'move_id':data.move_id.id or False,
                                         'move_line_id':data.id or False,
                                         'account_id': data.account_id.id,
                                         'label':data.name,
                                         'date': data.date,
                                         'due_date': data.date_maturity,
                                         'org_amount': abs(data.debit - data.credit),
                                         'balance_amount': abs(data.amount_residual),
                                         'all_amount':0.00
                                         }))
                
        res.update({'line_ids': lines,'due_cr_line_ids':lines2})
        
        return res

    line_ids = fields.One2many('match.invoices.line', 'parent_id')
    due_cr_line_ids = fields.One2many('match.invoices.line', 'parent_id2')
    
    def action_reconcile(self):
        if self._context['active_model'] and self._context['active_id']:
            active_record = self.env[self._context['active_model']].browse([self._context['active_id']])
            for rec in self:
                if rec.line_ids and rec.due_cr_line_ids:
                    amount = 0.00
                    allocated_amount = 0.00
                    for data in rec.line_ids:
                        amount += data.all_amount
                    for line in rec.due_cr_line_ids:
                        allocated_amount += line.all_amount
                        
                    if float_compare(amount,allocated_amount, precision_digits=3) > 0.00:
                        raise ValidationError(('Total of Debit Allocation Should Not be Greater than Total of Credit Allocation'))
                    move_line_obj = rec.due_cr_line_ids[0].move_line_id
                    for due in rec.due_cr_line_ids:
                        if due.all_amount > 0.00:
                            due_amount = 0.00
                            for line in rec.line_ids:
                                if line.all_amount >0.00:
                                    if due_amount <= due.all_amount:
                                        debit_move_id = line.move_line_id.id
                                        credit_move_id = due.move_line_id.id
                                        amount_currency = line.all_amount
                                        if not line.move_line_id.reconciled :#Checking if its already reconciled from base code
                                           partial_reco_ids = self.env['account.partial.reconcile'].search([('debit_move_id','=',debit_move_id),
                                                                                         ('credit_move_id','=',credit_move_id)
                                                                                         ],limit=1)#To avoid duplication of reconcilation entry
                                           if partial_reco_ids:
                                               partial_reco_ids.unlink()
                                           t = self.env['account.partial.reconcile'].create({
                                                 'debit_move_id': debit_move_id,
                                                 'credit_move_id': credit_move_id,
                                                 'amount': amount_currency,
                                                 'amount_currency': amount_currency,
                                                 'currency_id': self.env.user.company_id.currency_id.id,
                                             })
                                           due_amount += line.all_amount
                                           line.unlink()
                                        due.move_line_id.auto_reconcile_lines()
                                    else:
                                        break;
                                else:
                                    line.unlink()
    def unallocate_all(self):
        for rec in self:
            ctx = dict(self.env.context)
            return {
                'context': ctx,
                'name': ('Match Invoices'),
                'view_type': 'form',
                'view_mode': 'form',
                'res_model': 'match.invoices.wiz',
                'view_id': False,
                'type': 'ir.actions.act_window',
                'target': 'new',
            }
            
class MatchInvoicesLineWiz(models.TransientModel):
    _name = 'match.invoices.line'
    _description = 'Invoice Line Matching From Credit Note'
    
    move_id = fields.Many2one('account.move', "Journal Entry")
    move_line_id = fields.Many2one('account.move.line', "Journal Item")
    account_id = fields.Many2one('account.account', "Account")
    label = fields.Char(string='Label')
    date = fields.Date(string='Date')
    due_date = fields.Date(string='Due Date')
    org_amount = fields.Float(string='Original Amount',digits='Product Price')
    balance_amount = fields.Float(string='Open Balance',digits='Product Price')
    all_amount = fields.Float(string='Allocation',digits='Product Price')
    parent_id = fields.Many2one('match.invoices.wiz')
    parent_id2 = fields.Many2one('match.invoices.wiz')
    full_rec = fields.Boolean(string='Full Reconcile')
    
    @api.onchange('full_rec')
    def onchange_full_rec(self):
        if self.full_rec:
            self.all_amount = self.balance_amount
        else:
            self.all_amount =  0.00
            
    @api.onchange('all_amount')
    def onchange_all_amount(self):
        for rec in self:
            if float_compare(rec.balance_amount,rec.all_amount, precision_digits=3) < 0.00 and rec.balance_amount > 0.00 and rec.all_amount > 0.00:
                raise ValidationError("Allocation Amount Must be Less than Balance Amount")
        
        
        
