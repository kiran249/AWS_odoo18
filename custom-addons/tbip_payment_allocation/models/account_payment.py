# -*- encoding: utf-8 -*-
from ast import literal_eval
from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
from odoo.osv import expression
import logging
_logger = logging.getLogger(__name__)

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    invoice_ids = fields.Many2many('account.move', 'account_invoice_payment_rel', 'payment_id', 'invoice_id',
                                   string="Invoices", copy=False, readonly=True,
                                   help="""Technical field containing the invoice for which the payment has been generated.
                                       This does not especially correspond to the invoices reconciled with the payment,
                                       as it can have been generated first, and reconciled later""")

    payment_difference = fields.Monetary(compute='_compute_payment_difference', readonly=True)
    payment_difference_handling = fields.Selection(
        [('open', 'Keep open'), ('reconcile', 'Mark invoice as fully paid')],
        default='open', string="Payment Difference Handling", copy=False)
    writeoff_account_id = fields.Many2one('account.account', string="Difference Account",
                                          domain="[('deprecated', '=', False), ('company_id', '=', company_id)]",
                                          copy=False)
    writeoff_label = fields.Char(
        string='Journal Item Label',
        help='Change label of the counterpart that will hold the payment difference',
        default='Write-Off')
    bank_reference = fields.Char(string="Bank Reference", copy=False)
    cheque_reference = fields.Char(string="Cheque Reference", copy=False)
    effective_date = fields.Date('Effective Date',
                                 help='Effective date of PDC', copy=False,
                                 default=False)
    show_write_off = fields.Boolean(string="Show Write-Off", help="Indicates if the payment includes a write-off.")
    cheque_no = fields.Char(string="Cheque Serial No", copy=False)
    cheque_date = fields.Date(string="Cheque Date", copy=False)
    show_cheque_fields = fields.Boolean(string="Show Cheque Fields", default=False)
    salesperson_id = fields.Many2one('res.users',
        string='Salesperson'
    )

    # @api.onchange('payment_method_line_id')
    # def _onchange_payment_method_line(self):
    #     """Set show_cheque_fields based on payment method selection."""
    #     self.show_cheque_fields = self.payment_method_line_id.is_cheque if self.payment_method_line_id else False


    @api.onchange('payment_mode')
    def _onchange_payment_mode(self):
        """Toggle and clear cheque fields based on the selected payment mode."""
        is_cheque = bool(self.payment_mode) and self.payment_mode.payment_category == 'cheque'
        self.show_cheque_fields = is_cheque
        if not is_cheque:
            # wipe any cheque data entered under a previous cheque selection
            self.location_id = False
            self.cheque_book_id = False
            self.cheque_leaf_id = False
            self.cheque_number = False

    @api.onchange('show_cheque_fields')
    def _onchange_show_cheque_fields(self):
        """Clear cheque fields when show_cheque_fields is False."""
        if not self.show_cheque_fields:
            self.cheque_no = False
            self.cheque_date = False
    
    @api.depends('journal_id')
    def _compute_company_id(self):
        """Override to change company logic."""
        for payment in self:
            if payment.journal_id.company_id not in payment.company_id.parent_ids:
                payment.company_id = (self.env.company or payment.journal_id.company_id)._accessible_branches()[:1]

    
    @api.depends('journal_id', 'partner_id', 'partner_type', 'payment_type', 'company_id.accounting_method')
    def _compute_destination_account_id(self):
        super()._compute_destination_account_id()

        for pay in self:
            if pay.company_id.accounting_method == 'cash_basis':
                if pay.payment_type == 'inbound':
                    pay.destination_account_id = pay.company_id.interim_receivable_account_id
                elif pay.payment_type == 'outbound':
                    pay.destination_account_id = pay.company_id.interim_payable_account_id

            elif pay.company_id.accounting_method == 'modified_cash':
                if pay.payment_type == 'outbound':
                    pay.destination_account_id = pay.company_id.interim_payable_account_id

            elif pay.company_id.accounting_method == 'modified_accrual':
                if pay.payment_type == 'inbound':
                    pay.destination_account_id = pay.company_id.interim_receivable_account_id

            if not pay.destination_account_id:
                raise UserError(_("Destination account is not configured. Please configure Interim Accounts under company settings."))


    def get_allocation_lines_domain(self, account_id, partner):
        
        move_line_pool = self.env['account.move.line']
        partner_id = self.partner_id.id
        domain = [
            ('reconciled', '=', False),
            ('account_id', '=', account_id),
            ('move_id.state', '=', 'posted'),
            ('company_id','=',self.env.company.id),
            ('move_id.move_type', 'in', ['in_invoice', 'in_refund', 'out_invoice', 'out_refund']),
        ]
        domain = expression.AND([domain, [('balance', '!=', 0.0)]])
        if partner_id:
            domain = expression.AND([domain, [('partner_id', '=', partner_id)]])
        account = self.env['account.account'].browse(account_id)
        
        #company_ids = [self.company_id.id] + [child.id for child in self.company_id.parent_id.child_ids]
        company_ids = [self.company_id.id]
        if self.company_id.parent_id:
            company_ids.append(self.company_id.parent_id.id)
        domain.append(('move_id.state', '=', 'posted'))
        domain.append(('full_reconcile_id', '=', False))
        if self.segment1:
            domain.append(('move_id.segment1', '=', self.segment1.id))
        if self.segment2:
            domain.append(('move_id.segment2', '=', self.segment2.id))
        if self.segment3:
            domain.append(('move_id.segment3', '=', self.segment3.id))
        if self.segment4:
            domain.append(('move_id.segment4', '=', self.segment4.id))
        if self.segment5:
            domain.append(('move_id.segment5', '=', self.segment5.id))
        if self.segment6:
            domain.append(('move_id.segment6', '=', self.segment6.id))
        if self.segment7:
            domain.append(('move_id.segment7', '=', self.segment7.id))
        if self.segment8:
            domain.append(('move_id.segment8', '=', self.segment8.id))
        if self.segment9:
            domain.append(('move_id.segment9', '=', self.segment9.id))
        if self.segment10:
            domain.append(('move_id.segment10', '=', self.segment10.id))
        print("----------------------------------domain",domain)
        lines = move_line_pool.search(domain, order="date_maturity asc, id asc")
        return lines

    @api.onchange('payment_type', 'partner_id', 'destination_account_id','segment1','segment2','segment3','segment4','segment5','segment6','segment7','segment8','segment9','segment10')
    def onchange_partner_id(self):
        ICPSudo = self.env['ir.config_parameter'].sudo()
        payment_allocation_crde = literal_eval(
            ICPSudo.get_param('account.payment_allocation_crde', default='False'))
        self.due_line_ids = False
        self.due_cr_line_ids = False
        move_line_pool = self.env['account.move.line']
        credit = False
        debit = False
        if self.partner_type in ['customer', 'supplier']:
            if self.payment_type == 'inbound' and self.partner_type == 'customer':
                credit = False
                debit = True
            elif self.payment_type == 'outbound' and self.partner_type == 'customer':
                credit = False
                debit = True
            elif self.payment_type == 'outbound' and self.partner_type == 'supplier':
                debit = False
                credit = True
            elif self.payment_type == 'inbound' and self.partner_type == 'supplier':
                debit = False
                credit = True
        due_lines = []
        due_lines_cr = []
        due_amount = 0.0
        if self.payment_type != 'transfer' and self.partner_id:
            accounting_method = self.company_id.accounting_method
            account_id = False
            
            # if accounting_method == 'accrual':          
            #     account_id = self.destination_account_id.id if self.destination_account_id else False
    
            # elif accounting_method == 'cash_basis':
                
            #     if self.payment_type == 'inbound':  
            #         account_id = self.company_id.interim_receivable_account_id.id or False
            #     elif self.payment_type == 'outbound': 
            #         account_id = self.company_id.interim_payable_account_id.id or False
    
            # elif accounting_method == 'modified_cash':
            #     if self.payment_type == 'inbound':
            #         account_id = self.destination_account_id.id if self.destination_account_id else False
            #     elif self.payment_type == 'outbound':
            #         account_id = self.company_id.interim_payable_account_id.id or False
    
            # elif accounting_method == 'modified_accrual':
            #     if self.payment_type == 'inbound':
            #         account_id = self.company_id.interim_receivable_account_id.id or False
            #     elif self.payment_type == 'outbound':
            #         account_id = self.destination_account_id.id if self.destination_account_id else False
    
            
            # if not account_id:
            #     raise UserError(_("Please configure partner accounts !!!"))

            
            # if accounting_method == 'cash_basis':
            #     if self.payment_type == 'inbound':
            #         account_id = self.company_id.interim_receivable_account_id.id or False
            #     elif self.payment_type == 'outbound':
            #         account_id = self.company_id.interim_payable_account_id.id or False
            #     else:
            #         account_id = self.destination_account_id.id if self.destination_account_id else False
            # else:
            #     account_id = self.destination_account_id.id if self.destination_account_id else False
            #
            # if not account_id:
            #     raise UserError(_("Please configure partner accounts !!!"))
            lines = self.get_allocation_lines_domain(self.destination_account_id.id, self.partner_id)
            print("---------------------lines----------------------",lines)
            for move_line in lines:
                if move_line.company_id.id == self.env.company.id:
                    if move_line.move_id.move_type == 'out_refund':
                        print("__move_line__", credit, move_line.debit, debit, move_line.credit)
    
                    if (credit and move_line.debit != 0.00) or (debit and move_line.credit != 0.00):
                        if payment_allocation_crde:
                            if move_line.move_id.move_type == 'out_refund':
                                print("TEST")
                            vals2 = {
                                'move_line_id': move_line.id,
                                'account_id': move_line.account_id.id,
                                'date': move_line.date,
                                'due_date': move_line.date_maturity,
                                'org_amount': abs(move_line.debit - move_line.credit),
                                'full_rec': False,
                                'balance_amount': abs(move_line.amount_residual),
                                # 'all_amount':abs(move_line.amount_residual),
                                'label': move_line.name,
                            }
                            due_lines_cr.append((0, 0, vals2))
                            due_amount += abs(move_line.debit - move_line.credit)
                    else:
                        vals = {
                            'move_line_id': move_line.id,
                            'company_id': move_line.company_id.id,
                            'account_id': move_line.account_id.id,
                            'label': move_line.name,
                            'date': move_line.date,
                            'due_date': move_line.date_maturity,
                            'org_amount': abs(move_line.debit - move_line.credit),
                            'balance_amount': abs(move_line.amount_residual),
                        }
                        due_lines.append((0, 0, vals))
        self.due_line_ids = due_lines
        self.due_cr_line_ids = due_lines_cr
        
    def action_set_allocation_values(self):
        for rec in self:
            rec._compute_payment_difference()
            rec._get_allocated_amount()
    
    @api.depends('due_line_ids.all_amount', 'due_line_ids', 'amount', 'due_cr_line_ids',
                 'due_cr_line_ids.all_amount')
    def _get_allocated_amount(self):
        
        amount = 0.00
        ICPSudo = self.env['ir.config_parameter'].sudo()
        payment_allocation_crde = literal_eval(
            ICPSudo.get_param('account.payment_allocation_crde', default='False'))
        for rec in self:
            for line in rec.due_line_ids:
                amount += round(line.all_amount, 2)
            if payment_allocation_crde:
                for line in rec.due_cr_line_ids:
                    amount -= round(line.all_amount, 2)
            rec.all_amount = round(amount, 2)

    @api.depends('invoice_ids', 'amount', 'date', 'currency_id', 'due_line_ids', 'due_line_ids.all_amount',
                 'due_cr_line_ids', 'due_cr_line_ids.all_amount')
    def _compute_payment_difference(self):
        for rec in self:
            rec.payment_difference = 0.00
            if rec.payment_type != 'transfer' and rec.all_amount != 0.00:
                sign = 1
                if rec.payment_type == 'outbound' and rec.partner_type == 'customer':
                    sign = -1
                if rec.payment_type == 'inbound' and rec.partner_type == 'supplier':
                    sign = -1
                    
                rec.payment_difference = rec.amount * sign - rec.all_amount
            elif not rec.due_line_ids or not rec.due_cr_line_ids and rec.state == 'draft':
                if len(rec.invoice_ids) == 0:
                    return
                if rec.invoice_ids[0].type in ['in_invoice', 'out_refund']:
                    rec.payment_difference = rec.amount - rec._compute_payment_amount(rec.invoice_ids,
                                                                                      rec.currency_id,
                                                                                      rec.journal_id,
                                                                                      rec.payment_date)
                else:
                    date = fields.Date.today()
                    rec.payment_difference = rec._compute_payment_amount(rec.invoice_ids, rec.currency_id,
                                                                         rec.journal_id, date) - rec.amount

    due_line_ids = fields.One2many('account.payment.line', 'payment_id', 'Due Lines', tracking=1,required=False)
    due_cr_line_ids = fields.One2many('account.payment.line', 'payment_id2', 'Due Cr Lines', tracking=1)
    all_amount = fields.Float('Allocated Amount', compute="_get_allocated_amount", store=True, tracking=1)
    write_off_detail_ids = fields.One2many('writeoff.details', 'payment_id', string="Write off Details", copy=True)
    move_line_writeoff_ids = fields.One2many('account.move.line', 'payment_write_off_id', readonly=True,
                                             copy=False)
    
    # def _prepare_move_line_default_vals(self, write_off_line_vals=None, force_balance=None):
    #     """Override to include write-off details and adjust the liquidity line's debit amount."""
    #     self.ensure_one()
    #
    #     line_vals_list = super()._prepare_move_line_default_vals(write_off_line_vals, force_balance)
    #     total_write_off_amount = sum(line.amount for line in self.write_off_detail_ids)
    #     if self.write_off_detail_ids:
    #
    #         if self.amount != total_write_off_amount or self.amount == 0:
    #             if total_write_off_amount:
    #                 if self.payment_type == 'outbound':
    #                     line_vals_list[1]['debit'] += total_write_off_amount
    #                     line_vals_list[1]['amount_currency'] += total_write_off_amount
    #                 else:
    #                     line_vals_list[1]['credit'] -= total_write_off_amount
    #                     line_vals_list[1]['amount_currency'] -= total_write_off_amount
    #
    #                 writeoff_line_vals = [
    #                     {
    #                         'name': line.name,
    #                         'account_id': line.writeoff_account_id.id,
    #                         'amount_currency': -line.amount if self.payment_type == 'outbound' else line.amount,
    #                         'currency_id': self.currency_id.id if self.currency_id else False,
    #                         'debit': 0.0 if self.payment_type == 'outbound' else line.amount,
    #                         'credit': -line.amount if self.payment_type == 'outbound' else 0.0,
    #                         'balance': -line.amount if self.payment_type == 'outbound' else line.amount,
    #                     }
    #                     for line in self.write_off_detail_ids
    #                 ]
    #
    #                 print("==============================line_vals_list==========================", line_vals_list)
    #                 print("==================================writeoff_line_vals=======================================", writeoff_line_vals)
    #
    #                 return line_vals_list + writeoff_line_vals
    #         else:
    #             bank_line = line_vals_list[0]
    #             writeoff_line_vals = [
    #                 {
    #                     'name': line.name,
    #                     'account_id': line.writeoff_account_id.id,
    #                     'amount_currency': line.amount if self.payment_type == 'outbound' else -line.amount,
    #                     'currency_id': self.currency_id.id if self.currency_id else False,
    #                     'credit': 0.0 if self.payment_type == 'outbound' else line.amount,
    #                     'debit': line.amount if self.payment_type == 'outbound' else 0.0,
    #                     'balance': line.amount if self.payment_type == 'outbound' else -line.amount,
    #                 }
    #                 for line in self.write_off_detail_ids
    #             ]
    #
    #             print("==============================bank_line==========================", bank_line)
    #             print("==================================writeoff_line_vals=======================================", writeoff_line_vals)
    #
    #             return [bank_line] + writeoff_line_vals
    #     else:
    #
    #         return super()._prepare_move_line_default_vals(write_off_line_vals, force_balance)
    
    def _prepare_move_line_default_vals(self, write_off_line_vals=None, force_balance=None):
        """Override to include write-off details and adjust the liquidity line's debit amount."""
        self.ensure_one()
    
        # Get the default line values from the parent method
        line_vals_list = super()._prepare_move_line_default_vals(write_off_line_vals, force_balance) or []
    
        # If no write-off details, return the original line values
        if not self.write_off_detail_ids:
            return line_vals_list
    
        # Determine payment direction
        is_outbound = self.payment_type == 'outbound'
        total_write_off_amount = sum(line.amount for line in self.write_off_detail_ids)
    
        # Only process write-offs if the amount doesn't match total write-off
        if self.amount != round(total_write_off_amount,2) or self.amount == 0:
            writeoff_line_vals = []
    
            # Iterate through write-off lines
            for line in self.write_off_detail_ids:
                writeoff_name = "Discount" if line.writeoff_account_id.discount_account else line.name
                # Writeoff line for the bank/liquidity account
                
                writeoff_line_vals.append({
                    'writeoff_id': line.id,
                    'name': writeoff_name,
                    'account_id': line_vals_list[1]['account_id'],
                    'amount_currency': line.amount if is_outbound else -line.amount,
                    'currency_id': self.currency_id.id if self.currency_id else False,
                    'debit': 0.0 if is_outbound else line.amount,
                    'credit': line.amount if is_outbound else 0.0,
                    'balance': line.amount if is_outbound else -line.amount,
                })
    
                # Writeoff line for the writeoff account
                writeoff_line_vals.append({
                    'writeoff_id': line.id,
                    'name': writeoff_name,
                    'account_id': line.writeoff_account_id.id,
                    'amount_currency': -line.amount if is_outbound else line.amount,
                    'currency_id': self.currency_id.id if self.currency_id else False,
                    'debit': line.amount if is_outbound else 0.0,
                    'credit': 0.0 if is_outbound else line.amount ,
                    'balance': -line.amount if is_outbound else line.amount ,
                })
    
            # Combine line_vals_list and writeoff_line_vals
            combined_lines = line_vals_list + writeoff_line_vals
            
            # Calculate total debit and credit
            total_debit = sum(line.get('debit', 0.0) for line in combined_lines)
            total_credit = sum(line.get('credit', 0.0) for line in combined_lines)
         
            return combined_lines

            
        bank_line = line_vals_list[0]
        writeoff_line_vals = [
            {
                'writeoff_id':line.id,
                'name': line.name,
                'account_id': line.writeoff_account_id.id,
                'amount_currency': line.amount if is_outbound else -line.amount,
                'currency_id': self.currency_id.id if self.currency_id else False,
                'credit': 0.0 if is_outbound else line.amount,
                'debit': line.amount if is_outbound else 0.0,
                'balance': line.amount if is_outbound else -line.amount,
            }
            for line in self.write_off_detail_ids
        ]
        return [bank_line] + writeoff_line_vals
        return line_vals_list
   

    
    @api.depends('move_id.name', 'state')
    def _compute_name(self):
        for payment in self:
            if payment.id and not payment.name and payment.state in ('in_process', 'paid'):
                if payment.move_id:
                    if payment.move_id.state == 'posted':
                        payment.name = payment.move_id.name
                else:
                    payment.name = self.env['ir.sequence'].with_company(payment.company_id).next_by_code(
                        'account.payment',
                        sequence_date=payment.date,
                    )
                

    def action_post(self):
        res = super(AccountPayment, self).action_post()
        for rec in self:
            # rec.onchange_partner_id()
            if rec.move_id:
                rec.move_id.cheque_no=rec.cheque_no
                rec.move_id.cheque_date=rec.cheque_date
            write_off_total = 0.0
            off_total = 0.0
            line_total = 0.0
            if rec.write_off_detail_ids:
                for wrt in rec.write_off_detail_ids:
                    write_off_total += abs(wrt.amount)
                off_total = write_off_total
                if round(off_total, 2) !=  round(rec.amount,2):
                    raise UserError(_("The total write-off amount cannot exceed the payment amount."))
                if rec.payment_difference != 0:
                    if round(off_total,2) > abs(rec.payment_difference):
                        raise UserError(_("The total write-off amount cannot exceed the payment difference."))
                # if rec.payment_type == 'outbound' and rec.partner_type == 'customer':
                #     off_total += rec.amount * -1
                # elif rec.payment_type == 'inbound' and rec.partner_type == 'supplier':
                #     off_total += rec.amount * -1
                # else:
                #     off_total += rec.amount
            if rec.payment_type == 'outbound' and rec.partner_type == 'customer':
                allocated_amount = rec.all_amount - off_total
                allocated_amount = allocated_amount * -1
            elif rec.payment_type == 'inbound' and rec.partner_type == 'supplier':
                allocated_amount = rec.all_amount - off_total
                allocated_amount = allocated_amount * -1
            else:
                allocated_amount = rec.all_amount - off_total
            _logger.info("  the allocated amount is  ................................................: %s",allocated_amount)
            _logger.info("  the off total is  ................................................: %s",off_total)
            _logger.info("  the actual payment is  ................................................: %s",rec.amount)
            _logger.info("  the all amount is  ................................................: %s",rec.all_amount)
            _logger.info("  the rounded allocated amount is  ................................................: %s",round(allocated_amount,2))
            
            if round(allocated_amount,2) > round(rec.amount,2):
                raise UserError(_("Payment Amount should be greater or equal to Allocated Amount!."))
            if rec.amount == 0.0: 
                raise UserError(_("Please enter the Payment Amount"))
            
            rec._create_payment_entry(rec.amount)
                
        return res

    def action_unallocate(self):
        for rec in self:
            if rec.due_line_ids:
                for line in rec.due_line_ids:
                    line.full_rec = False
                    line.all_amount = 0.0
            if rec.due_cr_line_ids:
                for line in rec.due_cr_line_ids:
                    line.full_rec = False
                    line.all_amount = 0.0
    
    # def action_validate(self):
    #     for rec in self:
    #         if rec.payment_type != 'transfer':
    #             rec._create_payment_entry(rec.amount)
    #             # rec.action_calculate_write_off()
    #         return super(AccountPayment, rec).action_validate()

    def _create_payment_entry(self, amount):
        context = dict(self._context or {})
        if amount == 0.0:  # If the amount is zero, they have to follow manual reconilation options
            raise UserError(_("Please enter the Payment Amount"))
        context_update = False
        if self.due_line_ids:
            for line in self.due_line_ids:
                if line.all_amount != 0.00:
                    context_update = True
        if self.due_cr_line_ids:
            for line in self.due_cr_line_ids:
                if line.all_amount != 0.00:
                    context_update = True
        ctx = self._context.copy()
        if context_update:
            ctx.update({'payment_allocation': True})
        accounting_method = self.company_id.accounting_method
        account_id = False

        # if accounting_method == 'accrual':
        #     account_id = self.destination_account_id.id if self.destination_account_id else False
    
        
        # elif accounting_method == 'cash_basis':
        #     if self.payment_type == 'inbound':
        #         account_id = self.company_id.interim_receivable_account_id.id
        #     elif self.payment_type == 'outbound':
        #         account_id = self.company_id.interim_payable_account_id.id
    
        
        # elif accounting_method == 'modified_cash':
        #     if self.payment_type == 'inbound':
        #         account_id = self.destination_account_id.id if self.destination_account_id else False
        #     elif self.payment_type == 'outbound':
        #         account_id = self.company_id.interim_payable_account_id.id
    
        
        # elif accounting_method == 'modified_accrual':
        #     if self.payment_type == 'inbound':
        #         account_id = self.company_id.interim_receivable_account_id.id
        #     elif self.payment_type == 'outbound':
        #         account_id = self.destination_account_id.id if self.destination_account_id else False
    
        # if not account_id:
        #     raise UserError(_("Please configure destination or interim accounts."))
        # if accounting_method == 'cash_basis':
        #     if self.payment_type == 'inbound':
        #         account_id = self.company_id.interim_receivable_account_id.id or False
        #     elif self.payment_type == 'outbound':
        #         account_id = self.company_id.interim_payable_account_id.id or False
        #     else:
        #         account_id = self.destination_account_id.id if self.destination_account_id else False
        # else:
        #     account_id = self.destination_account_id.id if self.destination_account_id else False
    
        aml_conditioned_lines = self.get_allocation_lines_domain(self.destination_account_id.id,
                                                                 self.partner_id)
        # print("---------------------aml_conditioned_lines----------------------",aml_conditioned_lines)
    
        # aml_conditioned_lines = self.get_allocation_lines_domain(self.destination_account_id.id,
        #                                                          self.partner_id)
        move_line_obj = self.env['account.move.line']
        payment_move_id = self.move_id
    
        move_line_obj += payment_move_id.line_ids.filtered(
            lambda r: r.account_id.account_type in ('liability_payable', 'asset_receivable'))

        # Guard: the reconciliation below indexes move_line_obj[0] in four
        # places. When the payment's own move has no payable/receivable line
        # (e.g. cash/cheque payments whose counterpart is a bank/cash account),
        # this recordset is empty and [0] raised IndexError on confirm. In that
        # case there is nothing on the payment side to reconcile against, so we
        # skip the allocation/reconcile step entirely and let posting proceed.
        if not move_line_obj:
            return
        full_reco_move_lines = []
        partial_reco_move_lines = []
        debit_move_id = False
        credit_move_id = False
        # For allocating the debits
        for line in self.due_line_ids:
            if line.all_amount != 0.00:
                full_reco_move_lines.append(int(line.move_line_id))
                move = line.move_line_id.move_id
                move.write({'matched_payment_ids': [(4, self.id)]})
                if aml_conditioned_lines:
                    if line.move_line_id and round(line.all_amount,2) > round(abs(line.move_line_id.amount_residual),2):
                        raise UserError(
                            _("Allocated Amount(%s) of (%s) is Mismatch with OpenBalance (%s) .Please Re-Allocate the Amount in the Payment!.") % (
                                round(line.all_amount,2), line.move_line_id.display_name,
                                round(abs(line.move_line_id.amount_residual),2)))
    
                    if self.partner_type == 'customer':
                        debit_move_id = line.move_line_id.id
                        credit_move_id = move_line_obj[0].id 
                    else:
                        debit_move_id = move_line_obj[0].id
                        credit_move_id = line.move_line_id.id
                    if self.currency_id.id != self.company_id.currency_id.id:
                        amount_currency = self.currency_id.with_context(self._context).compute(line.all_amount,
                                                                                               self.company_id.currency_id)
                    else:
                        amount_currency = line.all_amount
    
                    if not line.move_line_id.reconciled:  # Checking if its already reconciled from base code
                        partial_reco_ids = self.env['account.partial.reconcile'].search(
                            [('debit_move_id', '=', debit_move_id),
                             ('credit_move_id', '=', credit_move_id)
                             ], limit=1)  # To avoid duplication of reconcilation entry
                        if partial_reco_ids:
                            partial_reco_ids.unlink()
                        res=self.env['account.partial.reconcile'].create({
                            'debit_move_id': debit_move_id or False,
                            'credit_move_id': credit_move_id or False,
                            'amount': amount_currency or False,
                            'debit_currency_id': self.currency_id.id or False,
                            'credit_currency_id': self.currency_id.id or False,
                            'debit_amount_currency': amount_currency or False,
                            'credit_amount_currency': amount_currency or False,
                        })
                        accounting_method = self.company_id.accounting_method
                        if accounting_method not in ['cash_accrual']:
                            res._create_tax_cash_basis_moves()
                #else:
                #    print(self)
                #    raise UserError(_("There is no Allocation Lines !!!"))
    
        # For allocating the credits
        if self.due_cr_line_ids:
            for line in self.due_cr_line_ids:
                move = line.move_line_id.move_id
                move.write({'matched_payment_ids': [(4, self.id)]})
                if self.partner_type == 'customer':
                    debit_move_id = move_line_obj[0].id
                    credit_move_id = line.move_line_id.id
                else:
                    debit_move_id = line.move_line_id.id
                    credit_move_id = move_line_obj[0].id
                if line.all_amount != 0.00:
                    if self.currency_id.id != self.company_id.currency_id.id:
                        amount_currency = self.currency_id.with_context(self._context).compute(line.all_amount,
                                                                                               self.company_id.currency_id)
                    else:
                        amount_currency = line.all_amount
                    if not line.move_line_id.reconciled:  # Checking if its already reconciled from base code
                        partial_reco_ids = self.env['account.partial.reconcile'].search(
                            [('debit_move_id', '=', debit_move_id),
                             ('credit_move_id', '=', credit_move_id)
                             ], limit=1)  # To avoid duplication of reconcilation entry
                        if partial_reco_ids:
                            partial_reco_ids.unlink()
                        test = self.env['account.partial.reconcile'].create({
                            'debit_move_id': debit_move_id,
                            'credit_move_id': credit_move_id,
                            'amount': amount_currency,
                            # 'amount_currency': amount_currency,
                            'debit_currency_id': self.currency_id.id,
                            'credit_currency_id': self.currency_id.id,
                            'debit_amount_currency': amount_currency,
                            'credit_amount_currency': amount_currency,
                        })
                        accounting_method = self.company_id.accounting_method
                        if accounting_method not in ['cash_accrual']:
                            test._create_tax_cash_basis_moves()
        invoice_lines = move_line_obj.filtered(lambda l: not l.reconciled)
        for record_set in (self.reconciled_bill_ids, self.reconciled_invoice_ids):
            for rec in record_set:
                for line in invoice_lines:
                    rec.js_assign_outstanding_line(line.id)
        # invoice_line = payment_move_id.line_ids.filtered(
        #     lambda l: l.account_id.account_type in ('liability_payable', 'asset_receivable') and not l.reconciled
        # )
        # for reconsilled_bill in self.reconciled_bill_ids:
        #
        #     for line in invoice_line:
        #         reconsilled_bill.js_assign_outstanding_line(line.id) 
        # for reconsilled_bill in self.reconciled_invoice_ids:
        #
        #     for line in invoice_line:
        #         reconsilled_bill.js_assign_outstanding_line(line.id)                
        # remaining_moves = move_line_obj.auto_reconcile_lines()
        #
        # # For creating write off entry and reconcile with this entry
        # writeoff_to_reconcile_obj = self.env['account.move.line']
        # if self.write_off_detail_ids and self.payment_difference != 0.00:
        #     for write_acc in self.write_off_detail_ids:
        #         writeoff_acc_id = write_acc.writeoff_account_id.id
        #         writeoff_journal_id = write_acc.writeoff_journal_id.id
        #         if self.partner_type=='customer':
        #             if self.payment_difference > 0:
        #                 sign = 1
        #             else:
        #                 sign = -1;
        #         else:
        #             if self.payment_difference > 0:
        #                 sign = -1
        #             else:
        #                 sign = 1;
        #         debit, credit, amount_currency, currency_id = move_line_obj.with_context(date=self.payment_date).compute_amount_fields(abs(write_acc.amount) *sign, self.currency_id, self.company_id.currency_id, self.currency_id)
        #         if writeoff_acc_id and writeoff_journal_id: #and remaining_moves:
        #             writeoff_vals = {
        #                  'account_id': writeoff_acc_id,
        #                  'journal_id': writeoff_journal_id,
        #                  'debit':debit,
        #                  'credit':credit,
        #                  'name':write_acc.name,
        #                  'payment_write_off_id':self.id,
        #             }
        #         writeoff_to_reconcile = remaining_moves._create_writeoff(writeoff_vals)
        #         if self.currency_id.id != self.company_id.currency_id.id:
        #             amount_currency = self.currency_id.with_context(self._context).compute(write_acc.amount, self.company_id.currency_id)
        #         else:
        #             amount_currency = write_acc.amount
        #         self.env['account.partial.reconcile'].create({
        #              'debit_move_id': move_line_obj.id,
        #              'credit_move_id': writeoff_to_reconcile.id,
        #              'amount': amount_currency,
        #              'amount_currency': amount_currency,
        #              'currency_id': writeoff_to_reconcile.currency_id.id,
        #              })
        #         writeoff_to_reconcile_obj+= writeoff_to_reconcile
        #
        # remaining_moves = (remaining_moves + writeoff_to_reconcile_obj).auto_reconcile_lines()
        print("-----------------------------------------1")
        return True
    
    
    def action_draft(self):
        res = super(AccountPayment, self).action_draft()
        self.move_id.button_cancel()
        self.move_id = False
        return res
    
    def cancel(self):
        move_line_obj = self.env['account.move']
        for rec in self:
            res = super(AccountPayment, rec).cancel()
            if rec.move_line_writeoff_ids:
                for move in rec.move_line_writeoff_ids:
                    move_line_obj += move.move_id
                for move in move_line_obj:
                    move.line_ids.remove_move_reconcile()
                    move.button_cancel()
                move_line_obj.unlink()
            return res
        
        
    def compute_segment_outstanding_amount(self):
        self.ensure_one()
        segment_fields = [
            f"segment{i}"
            for i in range(1, 10 + 1)
            if hasattr(self, f"segment{i}")
        ]
        domain = [
            ('partner_id', '=', self.partner_id.id),
            # ('amount_residual_signed', '>', 0),
           
        ]
        for seg in segment_fields:
            value = getattr(self, seg, False)
            if value:
                domain.append((seg, '=', value.id))
    
        moves = self.env['account.move'].search(domain)
    
        return sum(moves.mapped('amount_residual_signed'))

        
    # @api.constrains('state', 'move_id')
    # def _check_move_id(self):
    #     for payment in self:
    #         if (
    #             payment.state not in ('draft', 'canceled')
    #             and not payment.move_id
    #             and payment.outstanding_account_id
    #         ):
    #             raise ValidationError(_("A payment with an outstanding account cannot be confirmed without having a journal entry."))
    #         if payment.state == 'draft' and payment.move_id:
    #             continue
                #raise ValidationError(_("A payment cannot have a journal entry if it is not confirmed."))

class AccountPaymentLine(models.Model):
    _name = 'account.payment.line'
    _description = 'Account Payment Line'

    @api.onchange('full_rec')
    def onchange_full_rec(self):
        if self.full_rec:
            foreign_currency = False
            if self.payment_id:
                if self.payment_id.currency_id.id != self.payment_id.company_id.currency_id.id:
                    foreign_currency = True
            elif self.payment_id2:
                if self.payment_id2.currency_id.id != self.payment_id2.company_id.currency_id.id:
                    foreign_currency = True
            if not foreign_currency:
                self.all_amount = self.balance_amount
        else:
            self.all_amount = 0.0
        print(self.move_line_id,self.name,self.ref)

    @api.onchange('all_amount')
    def onchange_all_amount(self):
        amount_currency = 0.0
        if self.payment_id:
            if self.payment_id.currency_id.id != self.payment_id.company_id.currency_id.id:
                amount_currency = self.payment_id.currency_id.with_context(self._context)._convert(
                    self.all_amount, self.payment_id.company_id.currency_id)
        if self.payment_id2:
            if self.payment_id2.currency_id.id != self.payment_id2.company_id.currency_id.id:
                amount_currency = self.payment_id2.currency_id.with_context(self._context)._convert(
                    self.all_amount, self.payment_id2.company_id.currency_id)
        if round(self.all_amount,2) > round(self.balance_amount,2):
            self.all_amount = 0.00
            self.full_rec = False
        else:
            if self.all_amount != self.balance_amount:
                self.full_rec = False
            elif self.all_amount == self.balance_amount:
                self.full_rec = False
            if self.payment_id and amount_currency != 0.0 or self.payment_id2 and amount_currency != 0.0:
                all_amount_currency = self.balance_amount
                if all_amount_currency == amount_currency:
                    self.full_rec = False
                else:
                    self.full_rec = False

    move_line_id = fields.Many2one('account.move.line', 'Journal Item')
    name = fields.Char('Number', related='move_line_id.move_name', readonly=True, store=True)
    ref = fields.Char('Reference', related='move_line_id.ref', readonly=True, store=True)
    account_id = fields.Many2one('account.account', 'Account')
    date = fields.Date('Date')
    due_date = fields.Date('Due Date')
    org_amount = fields.Float('Original Amount')
    balance_amount = fields.Float('Open balance')
    full_rec = fields.Boolean('Full Reconcile', default=False)
    all_amount = fields.Float('Allocation')
    payment_id = fields.Many2one('account.payment', 'Payment Ref.',required=False)
    payment_id2 = fields.Many2one('account.payment', 'Payment Refs.',required=False)
    label = fields.Char('Label')
    company_id = fields.Many2one('res.company')
    

class WriteOffLines(models.Model):
    _name = 'writeoff.details'
    _description = 'Write Off Details'

    writeoff_account_id = fields.Many2one('account.account', 'CounterPart Account')
    name = fields.Char('Counterpart Comment')
    amount = fields.Float(string='Amount')
    payment_id = fields.Many2one('account.payment', string='Payment Ref')
    writeoff_journal_id = fields.Many2one('account.journal', string="Write off Journal") #
     
class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'
    
    writeoff_id = fields.Many2one('writeoff.details')
    payment_write_off_id = fields.Many2one('account.payment', 'Payment Ref.')
    
class AccountPaymentMethodLine(models.Model):
    _inherit = "account.payment.method.line"

    is_cheque = fields.Boolean(string="Cheque")
