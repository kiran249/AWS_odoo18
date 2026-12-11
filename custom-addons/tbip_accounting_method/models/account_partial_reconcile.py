from odoo import models,api,fields,_, Command
from odoo.exceptions import UserError, ValidationError

class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'


    @api.model
    def _prepare_cash_basis_base_line_vals(self, base_line, balance, amount_currency):
        """ Prepare values for base line in cash basis journal entry """
        print("-----------------------------------------_prepare_cash_basis_base_line_vals----------------------")
        if not self or any(partial.debit_move_id.company_id.accounting_method == 'accrual_basis' or
                           partial.credit_move_id.company_id.accounting_method == 'accrual_basis'
                           for partial in self):
            return self.env['account.move']


        account = getattr(base_line, 'real_account_id', False) or \
                base_line.company_id.account_cash_basis_base_account_id or \
                base_line.account_id

        name = (base_line.move_id.name or '') + '-' + (base_line.product_id.name or '')

        tax_ids = base_line.tax_ids.flatten_taxes_hierarchy().filtered(lambda x: x.tax_exigibility == 'on_payment')
        is_refund = base_line.is_refund
        tax_tags = tax_ids.get_tax_tags(is_refund, 'base')
        product_tags = base_line.tax_tag_ids.filtered(lambda x: x.applicability == 'products')
        all_tags = tax_tags + product_tags

        return {
            'name': name,
            'debit': balance if balance > 0.0 else 0.0,
            'credit': -balance if balance < 0.0 else 0.0,
            'amount_currency': amount_currency,
            'currency_id': base_line.currency_id.id,
            'partner_id': base_line.partner_id.id,
            'account_id': account.id,
            'tax_ids': [Command.set(tax_ids.ids)],
            'tax_tag_ids': [Command.set(all_tags.ids)],
            'analytic_distribution': base_line.analytic_distribution,
            'display_type': base_line.display_type,
        }


    def _create_tax_cash_basis_moves(self):
        """Create the tax cash basis journal entries (including no-tax cases)."""
        print("---------------------------------_create_tax_cash_basis_moves")
        tax_cash_basis_values_per_move = self._collect_tax_cash_basis_values()
        today = fields.Date.context_today(self)
        print("-----------------------------tax_cash_basis_values_per_move",tax_cash_basis_values_per_move)
        moves_to_create = []
        to_reconcile_after = []
        

        for move_values in tax_cash_basis_values_per_move.values():
            move = move_values['move']
            company = move.company_id
            method = company.accounting_method

            if move.move_type not in ('in_invoice', 'in_refund','out_invoice','out_refund') or company.accounting_method == 'cash_accrual':
                continue
            
            for partial_values in move_values['partials']:
                if move.move_type == 'in_invoice' and method in ('cash_basis','modified_cash'):
                    print("-------------------------------------_create_tax_cash_basis_moves",move,move.move_type)
                    self._process_in_invoice_cash_basis(move, move_values, partial_values, today, moves_to_create, to_reconcile_after)
                elif move.move_type == 'in_refund' and method in ('cash_basis','modified_cash'):
                    self._process_in_refund_cash_basis(move, move_values, partial_values, today, moves_to_create, to_reconcile_after)
                elif move.move_type == 'out_invoice' and method in ('cash_basis','modified_accrual'):
                    self._process_out_invoice_cash_basis(move, move_values, partial_values, today, moves_to_create, to_reconcile_after)
                elif move.move_type == 'out_refund' and method in ('cash_basis','modified_accrual'):
                    self._process_out_refund_cash_basis(move, move_values, partial_values, today, moves_to_create, to_reconcile_after)

        # --- Create and post all moves ---
        moves = self.env['account.move'].with_context(
            skip_invoice_sync=True,
            skip_invoice_line_sync=True,
            skip_account_move_synchronization=True,
        ).create(moves_to_create)
        print("-------------------------moves",moves)
        moves._post(soft=False)
        
        
        # --- Reconcile after posting ---
        reconciliation_plan = []
        for lines, move_index, sequence in to_reconcile_after:
            lines = lines.filtered(lambda x: not x.reconciled)
            if not lines:
                continue
            counterpart_line = moves[move_index].line_ids.filtered(lambda line: line.sequence == sequence)
            if not counterpart_line.reconciled:
                reconciliation_plan.append(counterpart_line + lines)

        self.env['account.move.line']._reconcile_plan(reconciliation_plan)
        return moves


    # ==============================
    # VENDOR BILL PROCESSING
    # ==============================

    def _process_in_invoice_cash_basis(self, move, move_values, partial_values, today, moves_to_create, to_reconcile_after):
        """Process cash basis for in_invoice: split debits, single credit."""
        partial = partial_values['partial']
        company = move.company_id
        journal = partial.company_id.tax_cash_basis_journal_id
        lock_date = company._get_user_fiscal_lock_date(journal)
        move_date = partial.max_date if partial.max_date > lock_date else today

        move_vals = {
            'move_type': 'entry',
            'date': move_date,
            'ref': move.name,
            'journal_id': journal.id,
            'company_id': company.id,
            'line_ids': [],
            'tax_cash_basis_rec_id': partial.id,
            'tax_cash_basis_origin_move_id': move.id,
            'fiscal_position_id': move.fiscal_position_id.id,
            'segment1': move.segment1.id if move.segment1 else False,
            'segment2': move.segment2.id if move.segment2 else False,
            'segment3': move.segment3.id if move.segment3 else False,
            'segment4': move.segment4.id if move.segment4 else False,
            'segment5': move.segment5.id if move.segment5 else False,
            'segment6': move.segment6.id if move.segment6 else False,
            'segment7': move.segment7.id if move.segment7 else False,
            'segment8': move.segment8.id if move.segment8 else False,
            'segment9': move.segment9.id if move.segment9 else False,
            'segment10': move.segment10.id if move.segment10 else False,
        }

        sequence = 0
        total_credit_amount_currency = 0.0
        total_credit_balance = 0.0

        to_process = move_values.get('to_process_lines') or []
        if not to_process:
            to_process = [
                ('base', line) for line in move.line_ids.filtered(
                    lambda l: l.account_id.account_type in ('expense', 'liability_payable')
                )
            ]

        for caba_treatment, line in to_process:
            amount_currency = line.currency_id.round(line.amount_currency * partial_values['percentage'])
            balance = partial_values['payment_rate'] and amount_currency / partial_values['payment_rate'] or 0.0

            if caba_treatment == 'tax':
                cb_line_vals = self._prepare_cash_basis_tax_line_vals(line, balance, amount_currency)
                counterpart_line_vals = self._prepare_cash_basis_counterpart_tax_line_vals(line, cb_line_vals)

                cb_line_vals['sequence'] = sequence
                counterpart_line_vals['sequence'] = sequence + 1
                sequence += 2

                move_vals['line_ids'] += [(0, 0, cb_line_vals), (0, 0, counterpart_line_vals)]

                if line.account_id.reconcile:
                    move_index = len(moves_to_create)
                    to_reconcile_after.append((line, move_index, counterpart_line_vals['sequence']))

            elif caba_treatment in ('base', 'regular'):
                cb_line_vals = self._prepare_cash_basis_base_line_vals(line, balance, amount_currency)
                if getattr(line, 'real_account_id', False):
                    cb_line_vals['account_id'] = line.real_account_id.id
                cb_line_vals['name'] = f"{move.name}-{line.product_id.display_name if line.product_id else ''}"

                cb_line_vals['sequence'] = sequence
                sequence += 1

                move_vals['line_ids'] += [(0, 0, cb_line_vals)]
                total_credit_amount_currency += cb_line_vals['amount_currency']
                total_credit_balance += cb_line_vals['debit'] - cb_line_vals['credit']

        if total_credit_balance:
            credit_account_id = company.account_cash_basis_base_account_id.id
            if not credit_account_id:
                raise UserError(_("Please configure 'Cash Basis Base Account' in Accounting Settings for %s.") % company.display_name)

            credit_line_vals = {
                'name': move.name,
                'debit': 0.0,
                'credit': total_credit_balance,
                'amount_currency': -total_credit_amount_currency,
                'currency_id': line.currency_id.id,
                'partner_id': line.partner_id.id,
                'account_id': credit_account_id,
                'analytic_distribution': line.analytic_distribution,
                'display_type': 'product',
                'sequence': sequence,
            }
            move_vals['line_ids'] += [(0, 0, credit_line_vals)]

        moves_to_create.append(move_vals)
        print("------------------------------moves_to_create---",moves_to_create)


    # ==============================
    # CREDIT BILL PROCESSING
    # ==============================

    def _process_in_refund_cash_basis(self, move, move_values, partial_values, today, moves_to_create, to_reconcile_after):
        """Create refund (in_refund) cash basis entries with debit/credit reversal."""
        partial = partial_values['partial']
        company = move.company_id
        journal = company.tax_cash_basis_journal_id
        lock_date = company._get_user_fiscal_lock_date(journal)
        move_date = partial.max_date if partial.max_date > lock_date else today

        move_vals = {
            'move_type': 'entry',
            'date': move_date,
            'ref': move.name,
            'journal_id': journal.id,
            'company_id': company.id,
            'line_ids': [],
            'tax_cash_basis_rec_id': partial.id,
            'tax_cash_basis_origin_move_id': move.id,
            'fiscal_position_id': move.fiscal_position_id.id,
            'segment1': move.segment1.id if move.segment1 else False,
            'segment2': move.segment2.id if move.segment2 else False,
            'segment3': move.segment3.id if move.segment3 else False,
            'segment4': move.segment4.id if move.segment4 else False,
            'segment5': move.segment5.id if move.segment5 else False,
            'segment6': move.segment6.id if move.segment6 else False,
            'segment7': move.segment7.id if move.segment7 else False,
            'segment8': move.segment8.id if move.segment8 else False,
            'segment9': move.segment9.id if move.segment9 else False,
            'segment10': move.segment10.id if move.segment10 else False,
        }

        sequence = 0
        total_debit_amount_currency = 0.0
        total_debit_balance = 0.0

        to_process = move_values.get('to_process_lines') or []
        if not to_process:
            to_process = [
                ('base', line) for line in move.line_ids.filtered(
                    lambda l: l.account_id.account_type in ('expense', 'liability_payable')
                )
            ]

        for caba_treatment, line in to_process:
            amount_currency = line.currency_id.round(line.amount_currency * partial_values['percentage'])
            balance = partial_values['payment_rate'] and amount_currency / partial_values['payment_rate'] or 0.0

            if caba_treatment == 'tax':
                cb_line_vals = self._prepare_cash_basis_tax_line_vals(line, balance, amount_currency)
                counterpart_line_vals = self._prepare_cash_basis_counterpart_tax_line_vals(line, cb_line_vals)

                cb_line_vals['sequence'] = sequence
                counterpart_line_vals['sequence'] = sequence + 1
                sequence += 2

                move_vals['line_ids'] += [(0, 0, cb_line_vals), (0, 0, counterpart_line_vals)]

                if line.account_id.reconcile:
                    move_index = len(moves_to_create)
                    to_reconcile_after.append((line, move_index, counterpart_line_vals['sequence']))

            elif caba_treatment in ('base', 'regular'):
                cb_line_vals = self._prepare_cash_basis_base_line_vals(line, balance, amount_currency)
                if getattr(line, 'real_account_id', False):
                    cb_line_vals['account_id'] = line.real_account_id.id
                cb_line_vals['name'] = f"{move.name}-{line.product_id.display_name if line.product_id else ''}"

                cb_line_vals['sequence'] = sequence
                sequence += 1

                move_vals['line_ids'] += [(0, 0, cb_line_vals)]
                total_debit_amount_currency += cb_line_vals['amount_currency']
                total_debit_balance += cb_line_vals['debit'] - cb_line_vals['credit']

        # Single debit line for all base lines (opposite of invoice)
        if total_debit_balance:
            debit_account_id = company.account_cash_basis_base_account_id.id
            if not debit_account_id:
                raise UserError(_("Please configure 'Cash Basis Base Account' in Accounting Settings for %s.") % company.display_name)

            debit_line_vals = {
                'name': move.name,
                'debit': abs(total_debit_balance),
                'credit': 0.0,
                'amount_currency': abs(total_debit_amount_currency),
                'currency_id': line.currency_id.id,
                'partner_id': line.partner_id.id,
                'account_id': debit_account_id,
                'analytic_distribution': line.analytic_distribution,
                'display_type': 'product',
                'sequence': sequence,
            }
            move_vals['line_ids'] += [(0, 0, debit_line_vals)]

        moves_to_create.append(move_vals)
    


    # ==============================
    # CUSTOMER INVOICE PROCESSING
    # ==============================

    def _process_out_invoice_cash_basis(self, move, move_values, partial_values, today, moves_to_create, to_reconcile_after):
        """Process cash basis for out_invoice: split credits (income), single debit (receivable)."""
        print("-------------_process_out_invoice_cash_basis----------------------")
        partial = partial_values['partial']
        company = move.company_id
        journal = partial.company_id.tax_cash_basis_journal_id
        lock_date = company._get_user_fiscal_lock_date(journal)
        move_date = partial.max_date if partial.max_date > lock_date else today

        move_vals = {
            'move_type': 'entry',
            'date': move_date,
            'ref': move.name,
            'journal_id': journal.id,
            'company_id': company.id,
            'line_ids': [],
            'tax_cash_basis_rec_id': partial.id,
            'tax_cash_basis_origin_move_id': move.id,
            'fiscal_position_id': move.fiscal_position_id.id,
            'segment1': move.segment1.id if move.segment1 else False,
            'segment2': move.segment2.id if move.segment2 else False,
            'segment3': move.segment3.id if move.segment3 else False,
            'segment4': move.segment4.id if move.segment4 else False,
            'segment5': move.segment5.id if move.segment5 else False,
            'segment6': move.segment6.id if move.segment6 else False,
            'segment7': move.segment7.id if move.segment7 else False,
            'segment8': move.segment8.id if move.segment8 else False,
            'segment9': move.segment9.id if move.segment9 else False,
            'segment10': move.segment10.id if move.segment10 else False,
        }
        print("------------------------------------move_vals",move_vals)
        sequence = 0
        total_debit_amount_currency = 0.0
        total_debit_balance = 0.0

        to_process = move_values.get('to_process_lines') or []
        if not to_process:
            # Handle no-tax case — pick all income/product lines
            to_process = [
                ('base', line) for line in move.line_ids.filtered(
                    lambda l: l.account_id.account_type in ('income', 'asset_receivable')
                )
            ]

        for caba_treatment, line in to_process:
            amount_currency = line.currency_id.round(line.amount_currency * partial_values['percentage'])
            balance = partial_values['payment_rate'] and amount_currency / partial_values['payment_rate'] or 0.0

            if caba_treatment == 'tax':
                cb_line_vals = self._prepare_cash_basis_tax_line_vals(line, balance, amount_currency)
                counterpart_line_vals = self._prepare_cash_basis_counterpart_tax_line_vals(line, cb_line_vals)

                cb_line_vals['sequence'] = sequence
                counterpart_line_vals['sequence'] = sequence + 1
                sequence += 2

                move_vals['line_ids'] += [(0, 0, cb_line_vals), (0, 0, counterpart_line_vals)]

                if line.account_id.reconcile:
                    move_index = len(moves_to_create)
                    to_reconcile_after.append((line, move_index, counterpart_line_vals['sequence']))

            elif caba_treatment in ('base', 'regular'):
                cb_line_vals = self._prepare_cash_basis_base_line_vals(line, balance, amount_currency)
                if getattr(line, 'real_account_id', False):
                    cb_line_vals['account_id'] = line.real_account_id.id
                cb_line_vals['name'] = f"{move.name}-{line.product_id.display_name if line.product_id else ''}"

                cb_line_vals['sequence'] = sequence
                sequence += 1

                move_vals['line_ids'] += [(0, 0, cb_line_vals)]
                total_debit_amount_currency += cb_line_vals['amount_currency']
                total_debit_balance += cb_line_vals['debit'] - cb_line_vals['credit']

        # Single debit line for all income lines (from interim receivable)
        if total_debit_balance:
            debit_account_id = company.interim_income_account_id.id
            if not debit_account_id:
                raise UserError(_("Please configure 'Interim Receivable Account' in Accounting Settings for %s.") % company.display_name)

            debit_line_vals = {
                'name': move.name,
                'debit': abs(total_debit_balance),
                'credit': 0.0,
                'amount_currency': abs(total_debit_amount_currency),
                'currency_id': line.currency_id.id,
                'partner_id': line.partner_id.id,
                'account_id': debit_account_id,
                'analytic_distribution': line.analytic_distribution,
                'display_type': 'product',
                'sequence': sequence,
            }
            move_vals['line_ids'] += [(0, 0, debit_line_vals)]
        print("-----------------------------move_vals--",move_vals)
        moves_to_create.append(move_vals)


    # ==============================
    # CUSTOMER CREDIT NOTE PROCESSING
    # ==============================

    def _process_out_refund_cash_basis(self, move, move_values, partial_values, today, moves_to_create, to_reconcile_after):
        """Process cash basis for out_refund: split debits (income reversal), single credit (receivable)."""
        partial = partial_values['partial']
        company = move.company_id
        journal = company.tax_cash_basis_journal_id
        lock_date = company._get_user_fiscal_lock_date(journal)
        move_date = partial.max_date if partial.max_date > lock_date else today

        move_vals = {
            'move_type': 'entry',
            'date': move_date,
            'ref': move.name,
            'journal_id': journal.id,
            'company_id': company.id,
            'line_ids': [],
            'tax_cash_basis_rec_id': partial.id,
            'tax_cash_basis_origin_move_id': move.id,
            'fiscal_position_id': move.fiscal_position_id.id,
            'segment1': move.segment1.id if move.segment1 else False,
            'segment2': move.segment2.id if move.segment2 else False,
            'segment3': move.segment3.id if move.segment3 else False,
            'segment4': move.segment4.id if move.segment4 else False,
            'segment5': move.segment5.id if move.segment5 else False,
            'segment6': move.segment6.id if move.segment6 else False,
            'segment7': move.segment7.id if move.segment7 else False,
            'segment8': move.segment8.id if move.segment8 else False,
            'segment9': move.segment9.id if move.segment9 else False,
            'segment10': move.segment10.id if move.segment10 else False,
        }

        sequence = 0
        total_credit_amount_currency = 0.0
        total_credit_balance = 0.0

        to_process = move_values.get('to_process_lines') or []
        if not to_process:
            to_process = [
                ('base', line) for line in move.line_ids.filtered(
                    lambda l: l.account_id.account_type in ('income', 'asset_receivable')
                )
            ]

        for caba_treatment, line in to_process:
            amount_currency = line.currency_id.round(line.amount_currency * partial_values['percentage'])
            balance = partial_values['payment_rate'] and amount_currency / partial_values['payment_rate'] or 0.0

            if caba_treatment == 'tax':
                cb_line_vals = self._prepare_cash_basis_tax_line_vals(line, balance, amount_currency)
                counterpart_line_vals = self._prepare_cash_basis_counterpart_tax_line_vals(line, cb_line_vals)

                cb_line_vals['sequence'] = sequence
                counterpart_line_vals['sequence'] = sequence + 1
                sequence += 2

                move_vals['line_ids'] += [(0, 0, cb_line_vals), (0, 0, counterpart_line_vals)]

                if line.account_id.reconcile:
                    move_index = len(moves_to_create)
                    to_reconcile_after.append((line, move_index, counterpart_line_vals['sequence']))

            elif caba_treatment in ('base', 'regular'):
                cb_line_vals = self._prepare_cash_basis_base_line_vals(line, balance, amount_currency)
                if getattr(line, 'real_account_id', False):
                    cb_line_vals['account_id'] = line.real_account_id.id
                cb_line_vals['name'] = f"{move.name}-{line.product_id.display_name if line.product_id else ''}"

                cb_line_vals['sequence'] = sequence
                sequence += 1

                move_vals['line_ids'] += [(0, 0, cb_line_vals)]
                total_credit_amount_currency += cb_line_vals['amount_currency']
                total_credit_balance += cb_line_vals['debit'] - cb_line_vals['credit']

        # Single credit line for all income lines (to interim receivable)
        if total_credit_balance:
            credit_account_id = company.interim_income_account_id.id
            if not credit_account_id:
                raise UserError(_("Please configure 'Interim Receivable Account' in Accounting Settings for %s.") % company.display_name)

            credit_line_vals = {
                'name': move.name,
                'debit': 0.0,
                'credit': abs(total_credit_balance),
                'amount_currency': -abs(total_credit_amount_currency),
                'currency_id': line.currency_id.id,
                'partner_id': line.partner_id.id,
                'account_id': credit_account_id,
                'analytic_distribution': line.analytic_distribution,
                'display_type': 'product',
                'sequence': sequence,
            }
            move_vals['line_ids'] += [(0, 0, credit_line_vals)]

        moves_to_create.append(move_vals)
        
        
    
   
