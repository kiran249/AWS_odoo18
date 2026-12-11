from odoo import models,fields, api, _
from odoo.tools import float_is_zero


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    real_account_id = fields.Many2one(
        'account.account',
        string='Real Account',
        readonly=True,
        help="Stores the original account before cash-basis override"
    )

    def _is_above_threshold(self, amount, threshold=None):
        """Return True only if amount is greater than configured threshold."""
        if threshold is None:
            threshold = float(
                self.env["ir.config_parameter"].sudo().get_param(
                    "tbip_purchase_extension.threshold_limit",
                    default=0.0,
                )
            )
        return abs(amount) > threshold

    def _compute_account_id(self):
        super()._compute_account_id()

        term_lines = self.filtered(lambda line: line.display_type == 'product' and line.move_id.move_type in ('in_invoice','in_refund'))
        payable_lines = self.filtered(lambda line: line.display_type == 'payment_term' and line.move_id.move_type in ('in_invoice','in_refund'))
        receivable_lines = self.filtered(lambda line: line.display_type == 'product' and line.move_id.move_type in ('out_invoice','out_refund'))
        receivable_term_lines = self.filtered(lambda line: line.display_type == 'payment_term' and line.move_id.move_type in ('out_invoice','out_refund'))
        for line in term_lines:
            line.real_account_id = line.account_id
            move = line.move_id
            company = move.company_id
            if company.accounting_method == 'cash_basis' and company.tax_exigibility:
                interim_account = company.account_cash_basis_base_account_id
                if interim_account:
                    line.account_id = interim_account.id
            elif company.accounting_method == 'modified_cash' and company.tax_exigibility:
                interim_account = company.account_cash_basis_base_account_id
                if interim_account:
                    line.account_id = interim_account.id
        for line in payable_lines:
            move = line.move_id
            company = move.company_id
            if company.accounting_method == 'cash_basis' and company.tax_exigibility:
                interim_account = company.interim_payable_account_id
                if interim_account:
                    line.account_id = interim_account.id
            elif company.accounting_method == 'modified_cash' and company.tax_exigibility:
                interim_account = company.interim_payable_account_id
                if interim_account:
                    line.account_id = interim_account.id
        for line in receivable_lines:
            line.real_account_id = line.account_id
            move = line.move_id
            company = move.company_id
            if company.accounting_method == 'cash_basis' and company.tax_exigibility:
                interim_account = company.interim_income_account_id
                if interim_account:
                    line.account_id = interim_account.id
            elif company.accounting_method == 'modified_accrual' and company.tax_exigibility:
                interim_account = company.interim_income_account_id
                if interim_account:
                    line.account_id = interim_account.id
        for line in receivable_term_lines:
            move = line.move_id
            company = move.company_id
            if company.accounting_method == 'cash_basis' and company.tax_exigibility:
                interim_account = company.interim_receivable_account_id
                if interim_account:
                    line.account_id = interim_account.id
            if company.accounting_method == 'modified_accrual' and company.tax_exigibility:
                interim_account = company.interim_receivable_account_id
                if interim_account:
                    line.account_id = interim_account.id
                    
                    
    def _prepare_analytic_distribution_line(self, distribution, account_ids, distribution_on_each_plan):
        vals = super()._prepare_analytic_distribution_line(
            distribution, account_ids, distribution_on_each_plan
        )
        company_method = self.company_id.accounting_method or self.env.company.accounting_method
        if company_method not in ['cash_basis', 'modified_cash']:
            return vals 
    
        move = self.move_id
        # if move.move_type == 'entry' and not self.env.context.get('from_payment_wizard'):
        #     return vals

        is_cash_basis_entry = (
                getattr(move, 'tax_cash_basis_origin_move_id', False)
                or getattr(move, 'tax_cash_basis_rec_id', False)
            )
        
        if move.move_type == 'entry' and not (self.env.context.get('from_payment_wizard') or is_cash_basis_entry):
            return vals
        
        if move.is_purchase_document() and self.account_id.account_type in ('expense', 'income') and move.move_type not in ['out_invoice','out_refund','entry']:
            # Previous logic supported Obligation creation for refund documents.
            # As per the current requirement, Obligation creation is skipped for IN Refunds.
            # Keep the previous sign logic commented for possible future use.
            # commitment_sign = 1 if move.move_type == 'in_refund' else -1
            if move.move_type == 'in_refund':
                print("\n\n\n_prepare_analytic_distribution_line.,1",move.move_type)
                return vals
            
            commitment_sign = -1
            real_acc = getattr(self, 'real_account_id', False) or self.account_id
            analytic_name = vals.get('name') or ''
            move_name = move.name or ''
            commitment_vals = vals.copy()
            commitment_vals.update({
                'name': f"[{move_name}] {analytic_name}".strip(),
                'general_account_id': real_acc.id,
                'amount': commitment_sign * abs(vals.get('amount', 0.0)),
                'is_commitment': True,
            })
            existing = self.env['account.analytic.line'].sudo().search([
                ('move_line_id', '=', self.id),
                ('is_commitment', '=', True),
            ], limit=1)
            if not existing:
                self.env['account.analytic.line'].sudo().create(commitment_vals)
                print("Bill Commitment Created:", commitment_vals)
            
            if (     
                    # move.move_type in ('in_invoice', 'in_refund')
                    move.move_type == 'in_invoice'
                    and move.invoice_origin
                    and self.real_account_id.account_type in ('expense', 'income')
                ):
                # Previous logic created a Commitment reversal for IN Refunds.
                # As per the current requirement, IN Refund Commitment creation/reversal is skipped.
                # Keep the previous sign logic commented for possible future use.
                # encumbrance_sign = -1 if move.move_type == 'in_refund' else 1
                print("\n\n_prepare_analytic_distribution_line..,2",move.move_type)
                encumbrance_sign = 1
                encumbrance_vals = vals.copy()
                encumbrance_vals.update({
                    'name': f"[{move_name}] Encumbrance Reversal".strip(),
                    'general_account_id': real_acc.id,
                    'amount': encumbrance_sign * abs(vals.get('amount', 0.0)),
                    'is_encumbrance': True,
                    'move_line_id': self.id,
                    'ref': move.invoice_origin or move.name,
                })
                Analytic= self.env['account.analytic.line']
                existing_encumbrance = Analytic.search([
                    ('move_line_id', '=', self.id),
                    ('is_encumbrance', '=', True),
                ], limit=1)

                if not existing_encumbrance:
                    Analytic.create(encumbrance_vals)
                    print("✅TBIP ACCOUNTING Method Encumbrance Reversal Created:", encumbrance_vals)
                else:
                    print("ℹ️ TBIP ACCOUNTING Method Encumbrance already exists for line", self.id)

        return vals

    def _create_analytic_lines(self):
        res = super()._create_analytic_lines()

        Analytic = self.env['account.analytic.line'].sudo()

        # Read threshold once
        threshold = float(
            self.env["ir.config_parameter"].sudo().get_param(
                "tbip_purchase_extension.threshold_limit",
                default=0.0,
            )
        )

        for line in self:
            company_method = (
                line.company_id.accounting_method
                or self.env.company.accounting_method
            )

            if company_method not in ['cash_basis', 'modified_cash']:
                continue

            move = line.move_id

            is_cash_basis_entry = (
                getattr(move, 'tax_cash_basis_origin_move_id', False)
                or getattr(move, 'tax_cash_basis_rec_id', False)
            )

            if (
                move.tax_cash_basis_origin_move_id.move_type in ('out_invoice', 'out_refund')
                or move.move_type in ('out_invoice', 'out_refund')
            ):
                continue

            if move.move_type == 'entry' and not is_cash_basis_entry:
                continue

            if move.move_type == 'entry' and not (
                self.env.context.get('from_payment_wizard')
                or is_cash_basis_entry
            ):
                continue

            if line.account_id.account_type in (
                'asset_cash',
                'liability_payable',
            ) or line.account_id.system_defined:
                continue

            real_acc = getattr(line, 'real_account_id', False) or line.account_id

            """On Addind Debit note to Bill record find origin that added was debit/bit if debit Sign make opposite"""
            origin_move_type = (
                move.tax_cash_basis_origin_move_id.move_type
                if is_cash_basis_entry and move.tax_cash_basis_origin_move_id
                else move.move_type
            )
            # Previous logic applied a negative sign for Debit Note / IN Refund transactions.
            # As per the current requirement, Obligation creation is skipped for IN Refunds.
            # Keep the previous sign logic commented for possible future use.
            # payment_sign = -1 if origin_move_type == 'in_refund' else 1

            if origin_move_type == 'in_refund':
                print('\nrefund payment entry...**..',origin_move_type)
                continue

            existing_commitment = Analytic.search([
                ('move_line_id', '=', line.id),
                ('is_commitment', '=', True),
            ], limit=1)

            if existing_commitment:
                existing_commitment.write({
                    'general_account_id': real_acc.id,
                })
                continue

            payment_sign = 1
            # Cancelling a payment unreconciles it, and Odoo reverses the cash
            # basis entry instead of deleting it. The reversal already carries a
            # negated balance, but abs() below throws it away - so flip the sign
            # here to cancel out the commitment booked when it was paid.
            if is_cash_basis_entry and move.reversed_entry_id:
                payment_sign = -payment_sign
            
            print('\n\nmove, move.tax_cash_basis_origin_move_id.move_type..',move.name, move.move_type, move.tax_cash_basis_origin_move_id.name, move.tax_cash_basis_origin_move_id.move_type)

            analytic_vals_list = line._prepare_analytic_lines()

            for vals in analytic_vals_list:
                amount = payment_sign * abs(vals.get('amount', 0.0))

                # ----------------------------------------------------
                # Threshold Validation
                # ----------------------------------------------------
                if not line._is_above_threshold(amount, threshold):
                    continue

                commitment_vals = vals.copy()

                analytic_name = vals.get('name') or ''
                move_name = move.name or ''

                commitment_vals.update({
                    'name': f"[{move_name}] {analytic_name}".strip(),
                    'amount': amount,
                    'is_commitment': True,
                    'general_account_id': real_acc.id,
                    'move_line_id': line.id,
                    'ref': move.name,
                })

                Analytic.create(commitment_vals)
                print("Payment Commitment Created: Tbip_accouning_method", commitment_vals)

        return res
        

        
    
    
    
   
    
   

    
    
    
    
    



    
    
    
  