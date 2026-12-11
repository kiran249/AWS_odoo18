from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError, ValidationError


class AccountMove(models.Model):
    _inherit = "account.move"


    is_bank_transfer = fields.Boolean(string="Is Bank Transfer")
    cash_limit_release_id = fields.Many2one('cash.release.t2.line',string='Cash Limit Release',readonly=True,)
    bank_transfer_available_balance = fields.Monetary(string='Available Balance',currency_field='company_currency_id',readonly=True,copy=False,)    
    bank_transfer_balance_message = fields.Char(
        string='Balance Status',
        readonly=True,
        copy=False,
    )
    bank_transfer_consumed_amount = fields.Monetary(string='Consumed Cash Limit',currency_field='company_currency_id',readonly=True,copy=False,)

    def _search_default_journal(self):

        # ==========================================================
        # BANK TRANSFER
        # ==========================================================
        if self.env.context.get('bank_transfer_voucher', False):

            journal = self.env['account.journal'].search([
                ('payment_type', '=', 'contra'),
                ('is_bank_transfer_journal', '=', True),
                '|',
                ('company_id', '=', self.company_id.id),
                ('company_id', '=', self.company_id.parent_id.id),
            ], limit=1)

            return journal.id

        # ==========================================================
        # CASH TRANSFER / CONTRA VOUCHER
        # ==========================================================
        if self.env.context.get('contra_voucher', False):

            journal = self.env['account.journal'].search([
                ('payment_type', '=', 'contra'),
                ('is_bank_transfer_journal', '=', False),
                '|',
                ('company_id', '=', self.company_id.id),
                ('company_id', '=', self.company_id.parent_id.id),
            ], limit=1)

            return journal.id

        # ==========================================================
        # EXISTING RECEIPT / PAYMENT / OTHER LOGIC
        # ==========================================================
        return super(AccountMove, self)._search_default_journal()

    @api.depends('company_id','invoice_filter_type_domain','is_bank_transfer',)
    def _compute_suitable_journal_ids(self):

        for move in self:

            # ==========================================================
            # BANK TRANSFER
            # ==========================================================

            if (
                move.move_type == 'entry'
                and (
                    move.is_bank_transfer
                    or self.env.context.get('bank_transfer_voucher')
                )
            ):
                domain = [
                    ('payment_type', '=', 'contra'),
                    ('is_bank_transfer_journal', '=', True),
                    ('company_id', 'in', [
                        move.company_id.id,
                        move.company_id.parent_id.id,
                    ]),
                ]

                journals = self.env['account.journal'].search(domain)

                move.suitable_journal_ids = [(6, 0, journals.ids)]

                continue

            # ==========================================================
            # EVERYTHING ELSE
            # LET EXISTING MODULES HANDLE IT
            # ==========================================================

            super(AccountMove, move)._compute_suitable_journal_ids()


    @api.constrains('is_bank_transfer','segment1','date','amount',)
    def _check_bank_transfer_cash_limit(self):
        for move in self:
            if not move.is_bank_transfer:
                continue

            move._validate_bank_transfer_cash_limit()
    

    def _get_bank_transfer_consumed_amount(self, release):
        self.ensure_one()

        if not release:
            return 0.0

        domain = [
            ('is_bank_transfer', '=', True),
            ('cash_limit_release_id', '=', release.id),
            ('state', '!=', 'cancel'),
            ('id', '!=', self.id),
        ]

        previous_transfers = self.env['account.move'].search(domain)
        return sum(previous_transfers.mapped('amount'))
    

    def _get_bank_transfer_cash_limit_release(self):
        self.ensure_one()

        if not self.is_bank_transfer:
            return self.env['cash.release.t2.line']

        if not self.segment1 or not self.date:
            return self.env['cash.release.t2.line']

        domain = [
            ('segment1', '=', self.segment1.id),
            ('release_id.state', '=', 'approved'),
            ('release_id.date_from', '<=', self.date),
            ('release_id.date_to', '>=', self.date),
        ]

        return self.env['cash.release.t2.line'].search(
            domain,
            limit=1,
        )
    
    @api.onchange('segment1', 'date', 'amount')
    def _onchange_bank_transfer_cash_limit(self):

        for move in self:

            if not move.is_bank_transfer:
                continue

            # Reset
            move.cash_limit_release_id = False
            move.bank_transfer_consumed_amount = 0.0
            move.bank_transfer_available_balance = 0.0
            move.bank_transfer_balance_message = False

            # --------------------------------------------------
            # Required fields
            # --------------------------------------------------

            if not move.segment1 or not move.date:
                continue

            # --------------------------------------------------
            # Find release
            # --------------------------------------------------

            release = move._get_bank_transfer_cash_limit_release()

            if not release:

                move.bank_transfer_balance_message = _('No Cash Limit Release was found ''for the selected Organization and date.')

                return {
                    'warning': {
                        'title': _('Cash Limit Release Not Found'),
                        'message': _(
                            'No applicable Cash Limit Release was found ''for the selected Organization and date.'
                        ),}}

            # --------------------------------------------------
            # Store release
            # --------------------------------------------------

            move.cash_limit_release_id = release

            # --------------------------------------------------
            # Already consumed
            # --------------------------------------------------

            consumed_amount = (move._get_bank_transfer_consumed_amount(release))

            move.bank_transfer_consumed_amount = consumed_amount

            # --------------------------------------------------
            # Remaining balance
            # --------------------------------------------------

            available_balance = (release.available_payment_amount - consumed_amount)

            move.bank_transfer_available_balance = max(available_balance,0.0,)

            # --------------------------------------------------
            # No balance
            # --------------------------------------------------

            if available_balance <= 0:

                move.bank_transfer_balance_message = _('Disbursement unavailable. ''Available balance is zero.')

                return {
                    'warning': {
                        'title': _('Disbursement Unavailable'),
                        'message': _(
                            'The Cash Limit Release has already '
                            'been fully utilized.'
                        ),}}

            # --------------------------------------------------
            # Amount exceeds balance
            # --------------------------------------------------

            if move.amount and move.amount > available_balance:

                move.bank_transfer_balance_message = _(
                    'Insufficient balance. Available: %s, '
                    'Requested: %s') % (available_balance,move.amount,)

                return {
                    'warning': {
                        'title': _('Insufficient Cash Limit'),
                        'message': _(
                            'Available Balance: %s\n'
                            'Bank Transfer Amount: %s') % (available_balance,move.amount,),}}

            # --------------------------------------------------
            # Balance available
            # --------------------------------------------------

            move.bank_transfer_balance_message = _('Available balance: %s') % available_balance

    # ==========================================================
    # VALIDATE BANK TRANSFER CASH LIMIT
    # ==========================================================
    def _validate_bank_transfer_cash_limit(self):

        for move in self:

            # ======================================================
            # ONLY BANK TRANSFERS
            # ======================================================

            if not move.is_bank_transfer:
                continue

            # ======================================================
            # ORGANIZATION
            # ======================================================

            if not move.segment1:
                raise ValidationError(
                    _(
                        'Please select an Organization '
                        'before saving the Bank Transfer.'
                    )
                )

            # ======================================================
            # DATE
            # ======================================================

            if not move.date:
                raise ValidationError(
                    _(
                        'Please select an Accounting Date '
                        'before saving the Bank Transfer.'
                    )
                )

            # ======================================================
            # AMOUNT
            # ======================================================

            if move.amount <= 0:
                raise ValidationError(
                    _(
                        'Please enter a Bank Transfer amount '
                        'before saving the Bank Transfer.'
                    )
                )

            # ======================================================
            # FIND CASH LIMIT RELEASE
            # ======================================================

            release = move._get_bank_transfer_cash_limit_release()

            if not release:
                raise ValidationError(
                    _(
                        'Disbursement is unavailable.\n\n'
                        'No applicable Cash Limit Release was found '
                        'for the selected Organization and date.'
                    )
                )

            # ======================================================
            # GET PREVIOUSLY CONSUMED AMOUNT
            # ======================================================

            consumed_amount = (move._get_bank_transfer_consumed_amount(release))

            # ======================================================
            # CALCULATE AVAILABLE BALANCE
            # ======================================================

            available_balance = (release.available_payment_amount - consumed_amount)

            # ======================================================
            # NO BALANCE
            # ======================================================

            if available_balance <= 0:
                raise ValidationError(
                    _(
                        'Disbursement is unavailable.\n\n'
                        'Cash Limit Release: %s\n'
                        'Weekly Balance: %s\n'
                        'Already Consumed: %s\n'
                        'Available Balance: 0'
                    ) % (
                        release.display_name,
                        release.available_payment_amount,
                        consumed_amount,
                    )
                )

            # ======================================================
            # AMOUNT EXCEEDS AVAILABLE BALANCE
            # ======================================================

            if move.amount > available_balance:
                raise ValidationError(
                    _(
                        'Insufficient cash limit balance.\n\n'
                        'Cash Limit Release: %s\n'
                        'Weekly Balance: %s\n'
                        'Already Consumed: %s\n'
                        'Available Balance: %s\n'
                        'Bank Transfer Amount: %s'
                    ) % (
                        release.display_name,
                        release.available_payment_amount,
                        consumed_amount,
                        available_balance,
                        move.amount,
                    )
                )

            # ======================================================
            # STORE INFORMATION
            # ======================================================

            move.cash_limit_release_id = release.id
            move.bank_transfer_consumed_amount = consumed_amount
            move.bank_transfer_available_balance = available_balance

    

    def action_post(self):
        for move in self:
            company = self.env.company
            enable_cash_plan_control = bool(company.enable_cash_plan_control)
            if enable_cash_plan_control:
                move.action_check_monthly_cash_plan()
        res = super().action_post()

        if self.env.company.enable_cash_plan_control:
            self._invalidate_monthly_cash_plan_lines()

        return res

    def _invalidate_monthly_cash_plan_lines(self):
        """
        remaining_amount is computed via a live search() against account.move.line,
        which the ORM's @api.depends can't track across models. Force a fresh
        compute for any plan line this posting could plausibly affect.
        """
        for move in self.filtered(lambda m: m.move_type == 'in_invoice'):
            accounts = move.invoice_line_ids.mapped(
                lambda l: l.real_account_id or l.account_id
            )
            if not accounts or not move.segment1:
                continue
            affected_lines = self.env['monthly.cash.plan.line'].search([
                ('account_id', 'in', accounts.ids),
                ('segment1', '=', move.segment1.id),
            ])
            affected_lines.invalidate_recordset(['remaining_amount'])

    def action_check_monthly_cash_plan(self):
        """Validate Vendor Bill against Monthly Cash Plan."""
       
        CashPlan = self.env["monthly.cash.plan"]

        for move in self:

            if move.move_type != "in_invoice":
                continue

            if not move.invoice_date:
                continue

            month = str(move.invoice_date.month)

            for bill_line in move.invoice_line_ids:

                account = bill_line.real_account_id or bill_line.account_id

                # Skip non-expense accounts
                if not account or account.account_type != "expense":
                    continue


                cash_plan = CashPlan.search([
                    ("plan_type", "=", "expenditure"),
                    ("state", "=", "approved"),
                    ("month_selection", "=", month),
                    ("fiscal_year_id.date_from", "<=", move.invoice_date),
                    ("fiscal_year_id.date_to", ">=", move.invoice_date),
                    ("line_ids.segment1", "=", move.segment1.id),
                    ("line_ids.account_id", "=", account.id),
                ], limit=1)

                if not cash_plan:
                    raise UserError(_(
                        "No approved Cash Plan found for account '%s'."
                    ) % account.display_name)

                cash_plan_line = cash_plan.line_ids.filtered(
                    lambda l:
                        l.segment1 == move.segment1
                        and l.account_id == account
                )[:1]

                if not cash_plan_line:
                    raise UserError(_(
                        "No Cash Plan line found for account '%s'."
                    ) % account.display_name)

                available = cash_plan_line.remaining_amount
                if move.currency_id != move.company_id.currency_id:
                    available = available / (move.exchange_rate or 1.0)
                if bill_line.price_subtotal > available:
                    currency = move.currency_id
                    raise UserError(_(
                        "Cash Plan amount exceeded.\n\n"
                        "Account: %s\n"
                        "Cash Plan Amount: %.2f %s\n"
                        "Bill Amount: %.2f %s"
                    ) % (
                        account.display_name,
                        available,
                        move.currency_id.symbol,
                        bill_line.price_subtotal,
                        move.currency_id.symbol,
                    ))
                return True

       
    def _check_cash_limit_releae_plan(self):
        """Validate Cash Limit Release Plan before registering payment."""
        CashPlan = self.env['cash.release.t2.line']

        for move in self:
            if move.move_type != 'in_invoice':
                continue

            if not move.invoice_date:
                raise UserError(_("Invoice Date is required."))

            expense_lines = move.invoice_line_ids.filtered(
                lambda l: (
                    (l.real_account_id or l.account_id)
                    and (l.real_account_id or l.account_id).account_type == "expense"
                )
            )

            if not expense_lines:
                continue
            domain = [
                ('release_id.state', '=', 'approved'),
                ('release_id.date_from', '<=', move.invoice_date),
                ('release_id.date_to', '>=', move.invoice_date),
            ]

            if move.segment1:
                domain.append(('segment1', '=', move.segment1.id))
            else:
                domain.append(('segment1', '=', False))

            cash_plan = CashPlan.search(domain, limit=1)

            if not cash_plan:
                raise UserError(_(
                    "No approved Cash Limit Release Plan found for:\n"
                    "Date : %s\n"
                    "Segment : %s"
                ) % (
                    move.invoice_date.strftime("%d/%m/%Y"),
                    move.segment1.display_name if move.segment1 else _("None")
                ))
            bill_amount = move.amount_residual
            release_amount = cash_plan.available_payment_amount

            if bill_amount > release_amount:
                raise UserError(_(
                    "Insufficient Cash Release Amount.\n\n"
                    "Available Release Amount : %.2f\n"
                    "Bill Amount : %.2f\n"
                    "Difference : %.2f"
                ) % (
                    release_amount,
                    bill_amount,
                    bill_amount - release_amount
                ))


    # def action_register_payment(self):
    #     company = self.env.company
    #     enable_cash_plan_control = bool(company.enable_cash_plan_control)
    #     if enable_cash_plan_control:
    #         self._check_cash_limit_releae_plan()
    #     return super().action_register_payment()