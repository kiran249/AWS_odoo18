# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models,api,_


class AccountMove(models.Model):
    _inherit = "account.move"
    
    debit_note_bool = fields.Boolean(string='Customer Debit Note?')
    # vendor_debit_note_bool = fields.Boolean(string='Vendor Debit Note?')
    # debit_note_bool = fields.Boolean(related="journal_id.debit_note_bool", store=True)
    
    exchange_rate = fields.Float(string='Exchange Rate' ,digits=(16, 12),default = 1)
    pay_from = fields.Many2one('account.account', string='Pay From')
    amount = fields.Monetary(string='Amount')
    cheque_no = fields.Char(string='Cheque NO')
    cheque_date = fields.Date(string='Cheque Date')
    cheque_details = fields.Boolean(related='journal_id.cheque_details')
    
    currency_bool = fields.Boolean(string='Currency Bool', compute='_compute_currency_bool')
    journal_payment_type = fields.Selection(
                    # [
                    # ('payment', 'Payment'),
                    # ('receipt', 'Receipt'),
                    # ('contra', 'Contra')
                    # ],
                      string='Payment Type',related='journal_id.payment_type')
    
    allow_journal_entries = fields.Boolean(string="Allow Journal Entries",related='journal_id.allow_journal_entries')
    sec_account_id = fields.Many2one('account.account',string="Account")
    voucher = fields.Boolean(string="Voucher",compute='get_voucher_value')
    show_matching = fields.Boolean('Show Matching',compute='_compute_show_matching')
    
    
    @api.model
    def default_get(self, fields_list):
        res = super(AccountMove, self).default_get(fields_list)
        # print(self._context)
        if (self._context.get('default_move_type') == 'out_invoice' and self._context.get('default_debit_note_bool')):
            self.debit_note_bool=True
        return res
    
    @api.depends()
    def _compute_show_matching(self):
        flag = False
        for rec in self:
            for line in rec.line_ids:
                if line.type in ['asset_receivable','liability_payable']:
                    flag = True
                    break
            rec.show_matching = flag
    
    
    def open_payment_matching_screen(self):
        # Open reconciliation view for customers/suppliers in Journal Entry
        move_line_id = False
        company_id = self.env.company.id
        domain = [('partner_id', '=',self.partner_id.id),('state', '=','posted'),('company_id', '=',company_id)]
        if self.partner_id.customer_rank ==1:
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
                          'partner_ids': [self.partner_id.id]}
    
        if move_line_id:
            action_context.update({'move_line_id': move_line_list})
        return {
            'type': 'ir.actions.client',
            'tag': 'manual_reconciliation_view',
            'context': action_context,
        }
    
    @api.depends('journal_payment_type')
    def get_voucher_value(self):
        for rec in self:
            rec.voucher=rec.journal_payment_type in ['payment','receipt','contra']
    
    @api.depends("journal_payment_type", "pay_from", "sec_account_id")
    def _get_account_domain(self):
        for record in self:
            record.pay_from_ids = False
            if record.journal_payment_type == 'contra':
                sec_account = self.env['account.account'].search([('use_in_contra', '=', True)]).ids
                pay_from = self.env['account.account'].search([('use_in_payments', '=', True)]).ids
                record.sec_account_ids = [(6, 0, sec_account)]
    
                if record.pay_from:
                    exclude_account = record.pay_from.id
                    sec_account_domain = [account_id for account_id in sec_account if account_id != exclude_account]
                    record.sec_account_ids = [(6, 0, sec_account_domain)]
    
                elif record.sec_account_id:
                    exclude_account = record.sec_account_id.id
                    pay_from_domain = [account_id for account_id in pay_from if account_id != exclude_account]
                    record.pay_from_ids = [(6, 0, pay_from_domain)]
            else:
                sec_account = self.env['account.account'].search(['|',('company_ids','=',record.company_id.id),('company_ids','=',record.company_id.parent_id.id)]).ids
                record.sec_account_ids = [(6, 0, sec_account)]
    
                pay_from = self.env['account.account'].search([('use_in_payments', '=', True)]).ids
                record.pay_from_ids = [(6, 0, pay_from)]
                
    @api.onchange('journal_payment_type')
    def _onchange_journal_payment_type(self):
        self._get_account_domain()
    
    sec_account_ids = fields.Many2many('account.account', 'account_move_sec_account_rel', 'move_id', 'account_id', string='Accounts',compute=_get_account_domain)
    pay_from_ids = fields.Many2many('account.account', 'account_move_pay_from_rel', 'move_id', 'account_id', string='Pay From Accounts',compute=_get_account_domain)
    # @api.model
    # def _get_default_journal(self):
    #     journal_obj = self.env['account.journal']
    #     if self.env.context.get('receipt_voucher', False):
    #             journal = journal_obj.search([
    #             ('payment_type', '=', 'receipt'),
    #             ('allow_journal_entries','=',True),
    #             ('company_id', '=', self.env.company.id),
    #         ], limit=1)
    #             if journal:
    #                 return journal
    #             else:
    #                 pass
    #     else:
    #         return super(AccountMove, self)._get_default_journal()
    
    @api.onchange('amount')
    def onchange_amount(self):
        for rec in self:
            rec.line_ids = False
            line_list = []
            if rec.amount:
                for line in rec.line_ids:
                    if line.auto_created:
                        line.move_id = False
                
                line_values= {'auto_created':True,
                                         'partner_id': rec.commercial_partner_id.id, 
                                         'currency_id': rec.currency_id.id or rec.company_currency_id.id,
                                         'name': rec.ref,'account_id':rec.pay_from.id or False,
                                         'amount_currency':-1*rec.amount if rec.journal_id.payment_type in ('payment','contra') else rec.amount}
                line_list.append((0, 0, line_values))
                if rec.sec_account_id:
                    sec_line_values =  {'auto_created':True,
                                             'partner_id': rec.commercial_partner_id.id, 
                                             'currency_id': rec.currency_id.id or rec.company_currency_id.id,
                                             'name': rec.ref,'account_id':rec.sec_account_id.id or False,
                                             'amount_currency':-1*rec.amount if rec.journal_id.payment_type in ('payment','contra') else rec.amount,
                                             'secondary_line':True}
                    line_list.append((0, 0, sec_line_values))
                rec.line_ids = line_list
                # rec.line_ids._onchange_amount_currency()
                for line in rec.line_ids:
                    line._onchange_amount_currency()
                    if line.move_id.journal_id.payment_type=='payment':
                        if line.debit > line.credit and line.amount_currency < 0:
                            line.amount_currency = -1 * line.amount_currency
                    if line.move_id.journal_id.payment_type=='receipt':
                        if line.debit < line.credit and line.amount_currency > 0:
                            line.amount_currency = -1 * line.amount_currency
                    if line.move_id.journal_id.payment_type=='contra':
                        if line.debit > line.credit and line.amount_currency < 0:
                            line.amount_currency = -1 * line.amount_currency
                
    
    
    
    @api.depends('company_id', 'invoice_filter_type_domain')
    def _compute_suitable_journal_ids(self):
        for record in self:
            domain=[]
            if self.env.context.get('receipt_voucher', False) or self.env.context.get('payment_voucher', False) or self.env.context.get('contra_voucher', False) and record.move_type == 'entry':
                self.suitable_journal_ids = False
                domain=['|',('company_id','=',record.company_id.id),('company_id','=',record.company_id.parent_id.id),('allow_journal_entries','=',True)]
                if self.env.context.get('receipt_voucher', False):
                    domain.append(('payment_type', '=', 'receipt'))
                elif self.env.context.get('payment_voucher', False):
                    domain.append(('payment_type', '=', 'payment'))
                elif self.env.context.get('contra_voucher', False):
                    domain.append(('payment_type', '=', 'contra'))
                suitable_journal_ids = self.env['account.journal'].search(domain)
                self.suitable_journal_ids =[(6, 0, suitable_journal_ids.ids)] if suitable_journal_ids else False
    
            else:
                res = super(AccountMove, self)._compute_suitable_journal_ids()
                return res
    
    
    @api.onchange('currency_id')
    def onchange_currency_id(self):
        for rec in self:
            if rec.currency_id:
                if rec.currency_id != rec.company_currency_id:
                    rec.exchange_rate = rec.currency_id.inverse_rate
                else:
                    rec.exchange_rate = 1
    
    
    @api.onchange('exchange_rate')
    def onchange_exchange_rate(self):
        if self.exchange_rate:
            if self.currency_id != self.company_id.currency_id:
                for line in self.line_ids:
                    balance = line.amount_currency*self.exchange_rate
                    line.balance = balance
                    line.debit = balance if balance > 0.0 else 0.0
                    line.credit = -1*balance if balance < 0.0 else 0.0
    
    
    
    @api.depends('company_currency_id', 'currency_id')
    def _compute_currency_bool(self):
        for move in self:
            move.currency_bool = move.company_currency_id.id == move.currency_id.id
    
    
    # @api.onchange('partner_id')
    # def onchange_partner_id(self):
    #     for rec in self:
    #         if rec.partner_id:
    #             rec.sec_account_id = rec.partner_id.property_account_receivable_id.id if rec.partner_id.customer_rank > rec.partner_id.supplier_rank else rec.partner_id.property_account_payable_id.id
    #         for line in rec.line_ids:
    #             line.partner_id = rec.partner_id
    
    
    
    @api.onchange('ref')
    def onchange_reference(self):
        if self.ref:
            for line in self.line_ids:
                line.name = self.ref
    
    @api.onchange('pay_from')
    def onchange_pay_from(self):
        if self.pay_from:
            for line in self.line_ids:
                line.account_id = self.pay_from
            if self.pay_from.currency_id:
                self.currency_id = self.pay_from.currency_id
            else:
                self.currency_id = self.company_id.currency_id
            self.onchange_currency_id()
        
    @api.onchange('sec_account_id')
    def onchange_sec_account_id(self):
        if self.sec_account_id:
            for line in self.line_ids:
                line.account_id = self.sec_account_id
            if self.sec_account_id.currency_id:
                self.currency_id = self.sec_account_id.currency_id
            else:
                self.currency_id = self.company_id.currency_id
            self.onchange_currency_id()
    
    # def create_sec_account_line(self,debit,credit):
    #     for rec in self:
    #         rec.line_ids.create(
    #             {'partner_id': rec.commercial_partner_id.id,
    #               'currency_id': rec.currency_id.id or rec.company_currency_id.id,
    #               'analytic_account_id': rec.analytic_account_id.id,
    #               'name': rec.ref,
    #               'account_id':rec.sec_account_id.id or False,
    #               'amount_currency':-1*rec.amount if rec.journal_id.payment_type=='payment' else rec.amount,
    #               'debit':credit,
    #               'credit':debit,
    #               'move_id':self.id
    #               }
    #             )
    def _search_default_journal(self):
        
        if self.env.context.get('receipt_voucher', False):
            return self.env['account.journal'].search(['|',('company_id','=',self.company_id.id),('company_id','=',self.company_id.parent_id.id),('payment_type', '=', 'receipt')], limit=1).id
        
        elif self.env.context.get('payment_voucher', False):
            return self.env['account.journal'].search(['|',('company_id','=',self.company_id.id),('company_id','=',self.company_id.parent_id.id),('payment_type', '=', 'payment')], limit=1).id
        
        elif self.env.context.get('contra_voucher', False):
            return self.env['account.journal'].search(['|',('company_id','=',self.company_id.id),('company_id','=',self.company_id.parent_id.id),('payment_type', '=', 'contra')], limit=1).id
        
        else:
            res = super(AccountMove, self)._search_default_journal()
            return res
                    
class AccountMoveLine(models.Model):
    _inherit = "account.move.line"
    
    @api.model
    def default_get(self, fields_list):
        res = super(AccountMoveLine, self).default_get(fields_list)
        #print("res-------fields_list-------------",res,fields_list,self.move_id,self.move_id.pay_from,self.move_id.partner_id.id)
        # if self.move_id.analytic_account_id:
        #     self.analytic_account_id = self.move_id.analytic_account_id
        if self.move_id and self.move_id.ref:
            res['name']= self.move_id.ref
        if self.move_id and self.move_id.pay_from:
           res['account_id']= self.move_id.pay_from.id
        if self.move_id and self.move_id.partner_id:
            res['partner_id'] = self.move_id.partner_id.id
        # if self.move_id.amount:    
        #     if self.move_id.journal_payment_type == 'payment':
        #         self.amount_currency = -1 * self.move_id.amount
        #     else:
        #         self.amount_currency = self.move_id.amount
        # analytic_account = res.get('analytic_account_id', False)
        # if analytic_account:
        #     # res['line_ids'] = [(0, 0, {'analytic_account_id': analytic_account_id})]
        #     res.update({'analytic_account_id': analytic_account})
        return res
    
    type = fields.Selection(
                    # [
                    # #('other', 'Regular'),
                    # ('asset_receivable', 'Receivable'),
                    # ('liability_payable', 'Payable'),
                    # #('liquidity', 'Liquidity')
                    # ],
                    related='account_id.account_type', string="Account Type")
    account_reconcile = fields.Boolean(related='account_id.reconcile')
    secondary_line = fields.Boolean("Sec Line")
    account_match_line_ids = fields.One2many('account.match.line','line_id',string='Account Match Line(s)')
    auto_created = fields.Boolean("Auto Created")
    
    @api.depends('debit', 'credit', 'amount_currency', 'account_id', 'currency_id', 'company_id',
                 'matched_debit_ids', 'matched_credit_ids')
    def _compute_amount_residual(self):
        """ Computes the residual amount of a move line from a reconcilable account in the company currency and the line's currency.
            This amount will be 0 for fully reconciled lines or lines from a non-reconcilable account, the original line amount
            for unreconciled lines, and something in-between for partially reconciled lines.
        """
        need_residual_lines = self.filtered(lambda x: x.account_id.reconcile or x.account_id.account_type in ('asset_cash', 'liability_credit_card'))
        # Run the residual amount computation on all lines stored in the db. By
        # using _origin, new records (with a NewId) are excluded and the
        # computation works automagically for virtual onchange records as well.
        stored_lines = need_residual_lines._origin

        if stored_lines:
            self.env['account.partial.reconcile'].flush_model()
            self.env['res.currency'].flush_model(['decimal_places'])

            aml_ids = tuple(stored_lines.ids)
            self._cr.execute('''
                SELECT
                    part.debit_move_id AS line_id,
                    'debit' AS flag,
                    COALESCE(SUM(part.amount), 0.0) AS amount,
                    ROUND(SUM(part.debit_amount_currency), curr.decimal_places) AS amount_currency
                FROM account_partial_reconcile part
                JOIN res_currency curr ON curr.id = part.debit_currency_id
                WHERE part.debit_move_id IN %s
                GROUP BY part.debit_move_id, curr.decimal_places
                UNION ALL
                SELECT
                    part.credit_move_id AS line_id,
                    'credit' AS flag,
                    COALESCE(SUM(part.amount), 0.0) AS amount,
                    ROUND(SUM(part.credit_amount_currency), curr.decimal_places) AS amount_currency
                FROM account_partial_reconcile part
                JOIN res_currency curr ON curr.id = part.credit_currency_id
                WHERE part.credit_move_id IN %s
                GROUP BY part.credit_move_id, curr.decimal_places
            ''', [aml_ids, aml_ids])
            amounts_map = {
                (line_id, flag): (amount, amount_currency)
                for line_id, flag, amount, amount_currency in self.env.cr.fetchall()
            }
        else:
            amounts_map = {}

        # Lines that can't be reconciled with anything since the account doesn't allow that.
        for line in self - need_residual_lines:
            line.amount_residual = 0.0
            line.amount_residual_currency = 0.0
            line.reconciled = False

        for line in need_residual_lines:
            # Since this part could be call on 'new' records, 'company_currency_id'/'currency_id' could be not set.
            comp_curr = line.company_currency_id or self.env.company.currency_id
            foreign_curr = line.currency_id or comp_curr

            # Retrieve the amounts in both foreign/company currencies. If the record is 'new', the amounts_map is empty.
            debit_amount, debit_amount_currency = amounts_map.get((line._origin.id, 'debit'), (0.0, 0.0))
            credit_amount, credit_amount_currency = amounts_map.get((line._origin.id, 'credit'), (0.0, 0.0))

            # Subtract the values from the account.partial.reconcile to compute the residual amounts.
            line.amount_residual = comp_curr.round(line.balance - debit_amount + credit_amount)
            line.amount_residual_currency = foreign_curr.round(line.amount_currency - debit_amount_currency + credit_amount_currency)
            line.reconciled = (
                comp_curr.is_zero(line.amount_residual)
                and foreign_curr.is_zero(line.amount_residual_currency)
                and line.parent_state != 'draft'
            )
    
    
    @api.onchange('debit')
    def _onchange_debit(self):
            for line in self:
                # if line.move_id.currency_id != line.move_id.company_id.currency_id:
                    if line.debit and line.amount_currency == 0:
                    # company = line.move_id.company_id
                    # balance = line.currency_id._convert(line.amount_currency, company.currency_id, company, line.move_id.date or fields.Date.context_today(line))
                        amount = line.debit/line.move_id.exchange_rate if line.currency_id != line.move_id.company_currency_id else line.debit
                        line.amount_currency = amount
        
    @api.onchange('credit')
    def _onchange_credit(self):
            for line in self:
                # if line.move_id.currency_id != line.move_id.company_id.currency_id:
                    if line.credit and line.amount_currency == 0:
                    # company = line.move_id.company_id
                    # balance = line.currency_id._convert(line.amount_currency, company.currency_id, company, line.move_id.date or fields.Date.context_today(line))
                        amount = -1*line.credit/line.move_id.exchange_rate if line.currency_id != line.move_id.company_currency_id else -1*line.credit
                        line.amount_currency = amount
    
    
    @api.depends('move_id')
    def _compute_balance(self):
        for line in self:
            if line.display_type in ('line_section', 'line_note'):
                line.balance = False
            elif not line.move_id.is_invoice(include_receipts=True):
                if line.currency_id != line.move_id.company_currency_id:
                    line.balance = line.amount_currency*line.move_id.exchange_rate if line.currency_id != line.move_id.company_currency_id else line.amount_currency
                else:
                    line.balance = -sum((line.move_id.line_ids - line).mapped('balance'))
            else:
                line.balance = 0
        
    
    @api.onchange('amount_currency')
    def _onchange_amount_currency(self):
            for line in self:
                # if line.move_id.currency_id != line.move_id.company_id.currency_id:
                # company = line.move_id.company_id
                # balance = line.currency_id._convert(line.amount_currency, company.currency_id, company, line.move_id.date or fields.Date.context_today(line))
                    balance = line.amount_currency*line.move_id.exchange_rate if line.currency_id != line.move_id.company_currency_id else line.amount_currency
                    debit = balance if balance > 0.0 else 0.0
                    credit = -1*balance if balance < 0.0 else 0.0
                    line.debit = debit if not line.secondary_line else credit
                    line.credit = credit if not line.secondary_line else debit
                    # if line.move_id.sec_account_id:
                    #     line.move_id.create_sec_account_line(line.debit,line.credit)
        
                    if not line.move_id.is_invoice(include_receipts=True):
                        continue
        
                    # line.update(line._get_fields_onchange_balance())
                    # line.update(line._get_price_total_and_subtotal())
            move_type = self.move_id.move_type or self._context.get('default_move_type', False)
            # if self.move_id.amount:    
            #     if self.move_id.journal_payment_type == 'payment':
            #         self.amount_currency = -1 * self.move_id.amount
            #     else:
            #         self.amount_currency = self.move_id.amount
        
            # if move_type and move_type == 'entry':
            #     if self.move_id.pay_from:
            #         self.account_id = self.move_id.pay_from.id
            #     elif self.partner_id.customer_rank > 0 and self.partner_id.supplier_rank > 0:
            #         self.account_id = False
            #     elif self.partner_id.customer_rank > 0:
            #         self.account_id = self.partner_id.property_account_receivable_id.id
            #     elif self.partner_id.supplier_rank > 0:
            #         self.account_id = self.partner_id.property_account_payable_id.id
            #     elif self.partner_id.customer_rank == 0 and self.partner_id.supplier_rank == 0:
            #         self.account_id = self.partner_id.property_account_payable_id.id
        
        
   
    
    # @api.onchange('partner_id')
    # def onchange_partner_set_account(self):
    #     move_type = self.move_id.move_type or self._context.get('default_move_type', False)
    #     # if self.move_id.amount:    
    #     #     if self.move_id.journal_payment_type == 'payment':
    #     #         self.amount_currency = -1 * self.move_id.amount
    #     #     else:
    #     #         self.amount_currency = self.move_id.amount
    #     if move_type and move_type == 'entry':
    #         if self.move_id.pay_from:
    #             self.account_id = self.move_id.pay_from.id
    #         elif self.partner_id.customer_rank > 0 and self.partner_id.supplier_rank > 0:
    #             self.account_id = False
    #         elif self.partner_id.customer_rank > 0:
    #             self.account_id = self.partner_id.property_account_receivable_id.id
    #         elif self.partner_id.supplier_rank > 0:
    #             self.account_id = self.partner_id.property_account_payable_id.id
    #         elif self.partner_id.customer_rank == 0 and self.partner_id.supplier_rank == 0:
    #             self.account_id = self.partner_id.property_account_payable_id.id
    


    def action_match(self):
        
        # values = self.env['account.match.wiz'].create({
        #                         'account_id': self.account_id.id,
        #                         'partner_id': self.partner_id.id,
        #                     })
    
        return {
            'type': 'ir.actions.act_window',
            'name': 'Account Match',
            'res_model': 'account.match.wiz',
            'view_mode': 'form',
            'target': 'new',
            # 'res_id': values.id,
            
        }
        
    def action_fully_reconciled(self):
            # print("self.matched_debit_ids-----------------",self.matched_debit_ids,self.matched_credit_ids)
            # self.open_reconcile_view()
            ids = self._all_reconciled_lines().filtered(lambda l: l.matched_debit_ids or l.matched_credit_ids).ids
            
            
            return {
                        'name': _('Journal Items'),
                        'view_type': 'list',
                        'view_mode': 'list',
                        'res_model': 'account.move.line',
                        'domain': [('id', 'in', ids)],
                        'target': 'current',
                        'view_id': self.env.ref('tbip_journal_voucher.view_account_move_line_form_inherit_zb_journal_voucher_reconciled').id,
                        'views': False,
                        'type': 'ir.actions.act_window'
                    }
    
    def action_partial_reconciled(self):
            # print("self.matched_debit_ids-----------------",self.matched_debit_ids)
            # self.open_reconcile_view()
            ids = self._all_reconciled_lines().filtered(lambda l: l.matched_debit_ids or l.matched_credit_ids).ids
            
            
            return {
                        'name': _('Journal Items'),
                        'view_type': 'list',
                        'view_mode': 'list',
                        'res_model': 'account.move.line',
                        'domain': [('id', 'in', ids)],
                        'target': 'current',
                        'view_id': self.env.ref('account.view_move_line_tree').id,
                        'views': False,
                        'type': 'ir.actions.act_window'
                    }
        
        
        
    @api.depends('currency_rate', 'balance')
    def _compute_amount_currency(self):
         for line in self:
            if line.move_id.voucher:  # ✅ Safe: check per line
                # if voucher, do nothing (pass)
                continue
            else:
                
                if line.amount_currency is False:
                    line.amount_currency = line.currency_id.round(line.balance * line.currency_rate)
                if line.currency_id == line.company_id.currency_id:
                    line.amount_currency = line.balance
                    
    @api.onchange('amount_currency', 'currency_id')
    def _inverse_amount_currency(self):
        for line in self:
            if line.currency_id == line.company_id.currency_id and line.balance != line.amount_currency:
                line.balance = line.amount_currency
            elif (
                line.currency_id != line.company_id.currency_id
                and not line.move_id.is_invoice(True)
                and not self.env.is_protected(self._fields['balance'], line)
            ):
                line.balance = line.company_id.currency_id.round(line.amount_currency / line.currency_rate)    
                
            elif line.currency_id != line.company_id.currency_id and not line.reconciled:
                balance = line.company_id.currency_id.round(line.amount_currency * line.move_id.exchange_rate)
                line.balance = balance
                
    # def unlink(self):
    #     for line in self:
    #         if line.name != '/':
    #            raise UserError(_("To keep the audit trail, you can not delete Record once they have been posted.\nInstead, you can cancel the Record."))
    #         else:
    #             return super(AccountPayment, line).unlink()



class AccountMatchLine(models.Model):
    _name = "account.match.line"
    _description = "Account Match Line"
    
    line_id = fields.Many2one('account.move.line', string='Move Line ID')
    
    move_line_id = fields.Many2one('account.move.line', string='Move Line')
    date = fields.Date(string='Date')
    reference = fields.Char(string='Reference')
    amount_currency = fields.Monetary(string='Amount')
    currency_id = fields.Many2one('res.currency',string='Currency')
    amount_residual_currency = fields.Monetary(string='Balance(FC)')
    allocation_bool = fields.Boolean()
    allocation = fields.Monetary(string='Allocation(FC)')
    
