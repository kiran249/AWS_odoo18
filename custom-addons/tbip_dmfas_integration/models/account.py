from odoo import models, fields, api

class AccountAccount(models.Model):
    _inherit = 'account.account'

    is_penalty =  fields.Boolean(string="Is Penalty")
    is_interest =  fields.Boolean(string="Is Interest")

class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'
    
    debt_schedule_id =  fields.Many2one('debt.commitment.schedule',string="Schedule")
    bill_type_id = fields.Many2one("bill.type",readonly=True,)
    
    debt_line_type = fields.Selection([
        ('commitment', 'Commitment'),
        ('commitment_reversal', 'Commitment Reversal'),
        ('obligation', 'Obligation'),
        ('obligation_reversal', 'Obligation Reversal'),
    ], string="Debt Line Type", index=True)

    debt_payment_request_id = fields.Many2one(
        'debt.commitment.payment.request',
        string="Payment Request",
        ondelete='set null',
        index=True,
    )
    original_currency_id = fields.Many2one('res.currency', string="Original Currency")
    original_amount = fields.Monetary(
        string="Original Amount", currency_field='original_currency_id')
    

    @api.model
    def _get_segment_field_map(self):
        """{'segment2': 'x_plan6_id', ...} built from each analytic plan's 'segments' value."""
        AnalyticPlan = self.env['account.analytic.plan']
        field_map = {}
        for i in range(1, 11):
            plan = AnalyticPlan.search([('segments', '=', f'segment{i}')], limit=1)
            if not plan:
                continue
            col = plan._column_name() if hasattr(plan, '_column_name') else None
            if col and col in self._fields:
                field_map[f'segment{i}'] = col
        return field_map


class AccountMove(models.Model):
    _inherit = 'account.move'
  
    payment_request_id = fields.Many2one('debt.commitment.payment.request',string="Payment Request")
    debt_schedule_id = fields.Many2one('debt.commitment.schedule',string="Schedule")
    is_debt = fields.Boolean(string="Is Debt")
    bill_type = fields.Selection(related='bill_type_id.bill_type',store=False,)
    loan_type = fields.Selection([
        ('opening_market_borrowing', 'Opening Market Borrowing'),
        ('negotiated_loans', 'Negotiated Loans'),
        ('investment_loan', 'Investment Loan'),
        ('subsidy_loan', 'Subsidy Loan'),
        ('term_loan', 'Term Loan')
    ], default='opening_market_borrowing',string="Loan Type")
    loan_reference_number = fields.Char(string="Loan Reference Number")
    debt_detail_id = fields.Many2one('debt.details',string="Contract")

    @api.model_create_multi
    def create(self, vals_list):
        Details = self.env['debt.details']
        for vals in vals_list:
            ref = (vals.get('loan_reference_number') or '').strip()
            if ref and not vals.get('debt_detail_id'):
                vals['debt_detail_id'] = Details._find_from_ref(ref).id or False
            elif vals.get('debt_detail_id') and not ref:
                vals['loan_reference_number'] = Details.sudo().browse(vals['debt_detail_id']).name
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('loan_reference_number') and 'debt_detail_id' not in vals:
            vals['debt_detail_id'] = self.env['debt.details']._find_from_ref(
                vals['loan_reference_number']).id or False
        return super().write(vals)

    @api.onchange('debt_detail_id')
    def _onchange_debt_detail_id(self):
        if self.debt_detail_id:
            self.loan_reference_number = self.debt_detail_id.name


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    debt_type = fields.Selection([
        ('principal', 'Principal'),
        ('interest', 'Interest'),
        ('penalty', 'Penalty'),
    ], string="Debt Type")

    debt_account_id = fields.Many2one('account.account',string="'Debt Account")
    original_currency_id = fields.Many2one("res.currency",string="Original Currency",)
    original_currency_amount = fields.Monetary(string="Original Amount",digits=(16, 2),currency_field="original_currency_id",)

    def _compute_account_id(self):
        super()._compute_account_id()

        for line in self:
            
            if (
                line.move_id.is_debt
                and line.debt_account_id
            ):
                line.real_account_id = line.debt_account_id

    def _prepare_analytic_distribution_line(self, distribution, account_ids, distribution_on_each_plan):
        vals = super()._prepare_analytic_distribution_line(
            distribution, account_ids, distribution_on_each_plan
        )

        if self.move_id.bill_type_id:
            vals['bill_type_id'] = self.move_id.bill_type_id.id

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

        if move.move_type == 'entry' and not (
            self.env.context.get('from_payment_wizard')
            or is_cash_basis_entry
        ):
            return vals

        # ==========================================================
        # DEBIT NOTE / REFUND CHECK
        # ==========================================================
        # For Debit Note:
        #     move.move_type = 'in_refund'
        #
        # For Debit Note payment / CABA entry:
        #     move.move_type = 'entry'
        #     move.tax_cash_basis_origin_move_id.move_type = 'in_refund'
        #
        # In both cases, obligation creation must be skipped.
        origin_move_type = (
            move.tax_cash_basis_origin_move_id.move_type
            if is_cash_basis_entry
            and move.tax_cash_basis_origin_move_id
            else move.move_type
        )

        if origin_move_type == 'in_refund':
            print(
                '\n'
                'tbip_dmfas_integration - Debit Note obligation skipped'
                '\nMove:',
                move.name,
                '\nMove Type:',
                move.move_type,
                '\nOrigin Move Type:',
                origin_move_type,
            )
            return vals
    
        real_acc = getattr(self, "real_account_id", False) or self.account_id
        analytic_name = vals.get("name") or ""
        move_name = move.name or ""

        # ==========================================================
        # DEBT REPAYMENT FLOW
        # ==========================================================
        if move.is_debt and self.product_id and self.debt_account_id:

            Analytic = self.env["account.analytic.line"].sudo()

            schedule = move.debt_schedule_id
            payment_request = move.payment_request_id

            debt_vals = {
                "debt_schedule_id": schedule.id if schedule else False,
                "debt_payment_request_id": payment_request.id if payment_request else False,
            }


            # --------------------------
            # Commitment
            # --------------------------
            existing_commitment = Analytic.search([
                ("move_line_id", "=", self.id),
                ("is_commitment", "=", True),
            ], limit=1)

            if not existing_commitment:

                commitment_vals = vals.copy()

                commitment_vals.update({
                    "name": f"[{move_name}] {analytic_name}".strip(),
                    "general_account_id": real_acc.id,
                    "amount": -abs(vals.get("amount", 0.0)),
                    "move_line_id": self.id,
                    "is_commitment": True,
                    "debt_line_type": "obligation",
                    **debt_vals,
                })

                Analytic.create(commitment_vals)

            # --------------------------
            # Encumbrance Reversal
            # --------------------------
            existing_reversal = Analytic.search([
                ("move_line_id", "=", self.id),
                ("is_encumbrance", "=", True),
            ], limit=1)

            if not existing_reversal:

                reversal_vals = vals.copy()

                reversal_vals.update({
                    "name": (
                        f"[{move_name}] Commitment Reversal -"
                        f"{move.invoice_origin}"
                    ),
                    "general_account_id": real_acc.id,
                    "amount": -abs(vals.get("amount", 0.0)),
                    "move_line_id": self.id,
                    "is_encumbrance": True,
                    "ref": move.invoice_origin or move.name,
                    "debt_line_type": "commitment_reversal",
                    **debt_vals,
                })

                Analytic.create(reversal_vals)

            return vals

        # ==========================================================
        # PURCHASE BILL COMMITMENT
        # ==========================================================
        if (
            move.is_purchase_document()
            and self.account_id.account_type in ('expense', 'income')
            and move.move_type not in [
                'out_invoice',
                'out_refund',
                'entry',
                'in_refund',
            ]
        ):
            real_acc = (
                getattr(self, 'real_account_id', False)
                or self.account_id
            )
            analytic_name = vals.get('name') or ''
            move_name = move.name or ''

            commitment_vals = vals.copy()

            commitment_vals.update({
                'name': f"[{move_name}] {analytic_name}".strip(),
                'general_account_id': real_acc.id,
                'amount': -abs(vals.get('amount', 0.0)),
                'is_commitment': True,
            })

            existing = self.env['account.analytic.line'].sudo().search([
                ('move_line_id', '=', self.id),
                ('is_commitment', '=', True),
            ], limit=1)

            if not existing:
                self.env['account.analytic.line'].sudo().create(
                    commitment_vals
                )
                print(
                    "Bill Commitment Created: "
                    "tbip_dmfas_integration",
                    commitment_vals,
                )

            # ======================================================
            # ENCUMBRANCE REVERSAL
            # ======================================================
            if (
                move.move_type == 'in_invoice'
                and move.invoice_origin
                and self.real_account_id.account_type in (
                    'expense',
                    'income',
                )
            ):
                encumbrance_vals = vals.copy()

                encumbrance_vals.update({
                    'name': (
                        f"[{move_name}] Commitment Reversal"
                    ).strip(),
                    'general_account_id': real_acc.id,
                    'amount': abs(vals.get('amount', 0.0)),
                    'is_encumbrance': True,
                    'move_line_id': self.id,
                    'ref': move.invoice_origin or move.name,
                })

                Analytic = self.env['account.analytic.line']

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

        for line in self:

            company_method = (
                line.company_id.accounting_method
                or self.env.company.accounting_method
            )

            if company_method not in ['cash_basis', 'modified_cash']:
                print("000000000")
                continue

            move = line.move_id

            is_cash_basis_entry = (
                getattr(move, 'tax_cash_basis_origin_move_id', False)
                or getattr(move, 'tax_cash_basis_rec_id', False)
            )

            # ==========================================================
            # FIND ORIGINAL MOVE TYPE
            # ==========================================================
            # Normal Debit Note:
            #     move.move_type = in_refund
            #
            # Debit Note Payment / CABA:
            #     move.move_type = entry
            #     origin.move_type = in_refund
            #
            origin_move_type = (
                move.tax_cash_basis_origin_move_id.move_type
                if is_cash_basis_entry
                and move.tax_cash_basis_origin_move_id
                else move.move_type
            )

            # ==========================================================
            # DEBIT NOTE / REFUND CHECK
            # ==========================================================
            if origin_move_type == 'in_refund':
                print(
                    '\n\n\n'
                    'tbip_dmfas_integration - Debit Note payment '
                    'obligation skipped'
                    '\nMove:',
                    move.name,
                    '\nMove Type:',
                    move.move_type,
                    '\nOrigin Move Type:',
                    origin_move_type,
                    '\nOrigin Move:',
                    (
                        move.tax_cash_basis_origin_move_id.name
                        if move.tax_cash_basis_origin_move_id
                        else False
                    ),
                    '\n\n'
                )
                continue

            # ==========================================================
            # CUSTOMER INVOICE / REFUND
            # ==========================================================
            if origin_move_type in (
                'out_invoice',
                'out_refund',
            ):
                continue

            if move.move_type == 'entry' and not is_cash_basis_entry:
                continue

            if move.move_type == 'entry' and not (
                self.env.context.get('from_payment_wizard')
                or is_cash_basis_entry
            ):
                continue

            if (
                line.account_id.account_type in (
                    'asset_cash',
                    'liability_payable',
                )
                or line.account_id.system_defined
            ):
                continue

            real_acc = (
                getattr(line, 'real_account_id', False)
                or line.account_id
            )

            print(
                "Processing Move Line: "
                "tbip_dmfas_integration",
                line.id,
                "Account:",
                line.account_id.id,
                "Real Account:",
                real_acc.id,
            )

            existing_commitment = Analytic.search([
                ('move_line_id', '=', line.id),
                ('is_commitment', '=', True),
            ], limit=1)

            if existing_commitment:
                existing_commitment.write({
                    'general_account_id': real_acc.id,
                })
                continue

            print(
                "Preparing analytic lines for Move Line:",
                line.id,
            )

            analytic_vals_list = line._prepare_analytic_lines()

            for vals in analytic_vals_list:

                commitment_vals = vals.copy()

                analytic_name = vals.get('name') or ''
                move_name = move.name or ''

                commitment_vals.update({
                    'name': (
                        f"[{move_name}] {analytic_name}"
                    ).strip(),
                    'amount': abs(
                        vals.get('amount', 0.0)
                    ),
                    'is_commitment': True,
                    'general_account_id': real_acc.id,
                    'move_line_id': line.id,
                    'ref': move.name,
                })

                Analytic.create(commitment_vals)

                print(
                    "Payment Obligation Created "
                    "(base-style): "
                    "tbip_dmfas_integration",
                    commitment_vals,
                )

        return res