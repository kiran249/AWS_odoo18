from odoo import models, fields, api, _
import base64
import io
from datetime import date

from odoo.exceptions import UserError,ValidationError


class Wso2DebtScheduleStaging(models.Model):
    _name = 'debt.schedule.staging'
    _description = 'Debt Schedule Staging'
    _rec_name = "debt_service_schedule_id"

    _inherit = ['mail.thread', 'mail.activity.mixin']


    debt_service_schedule_id = fields.Char(required=True,string="Schedule ID")

    loan_reference_number = fields.Char(required=True,string="Contract ID")

    due_date = fields.Date()

    expected_repayment_date = fields.Date()

    currency = fields.Char(string="Account Currency")

    due_principal_amount = fields.Monetary(currency_field="currency_id",)

    due_interest_amount = fields.Monetary(currency_field="currency_id",)

    due_penalty_amount = fields.Monetary(currency_field="currency_id",)

    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        required=True,
    )

    currency_id = fields.Many2one('res.currency',string="Currency")

    company_currency_id = fields.Many2one("res.currency",default=lambda self: self.env.company.currency_id)

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft',tracking=True)

    error_message = fields.Text()

    correlation_id = fields.Char()

    audit_log_id = fields.Many2one('audit.log.entry')

    payment_request_ids = fields.One2many('payment.request.staging','debt_schedule_id')

    principal_account_id = fields.Many2one("account.account",string="Principal Account",)

    penalty_account_id = fields.Many2one('account.account',string="Penalty Account",)

    interest_account_id = fields.Many2one('account.account',string="Interest Account",)

    analytic_line_id = fields.Many2one('account.analytic.line',string="Encumbrance Entry")
    analytic_line_ids = fields.Many2many('account.analytic.line',string='Encumbrance Lines')

    exchange_rate = fields.Float(string="Exchange Rate")

    principal_amount_lak = fields.Monetary(string="Principal Amount",currency_field="company_currency_id",)

    interest_amount_lak = fields.Monetary(string="Interest Amount",currency_field="company_currency_id",)

    penalty_amount_lak = fields.Monetary(string="Penalty Amount",currency_field="company_currency_id",)

    encumbrance_count = fields.Integer(compute="_compute_encumbrance_count")

    fiscal_year = fields.Char(string="Fiscal Year",compute="_compute_fiscal_year",store=True)

    loan_start_date = fields.Date(string="Loan Start Date")

    loan_end_date = fields.Date(string="Loan End Date")

    sanction_order_number = fields.Char(string="Sanction Order Number")

    loan_type = fields.Selection([
        ('opening_market_borrowing', 'Opening Market Borrowing'),
        ('negotiated_loans', 'Negotiated Loans'),
        ('investment_loan', 'Investment Loan'),
        ('subsidy_loan', 'Subsidy Loan'),
        ('term_loan', 'Term Loan')
    ], default='opening_market_borrowing',string="Loan Type")

    borrowing_terms = fields.Text(string="Borrowing Terms")



    @api.depends("expected_repayment_date")
    def _compute_fiscal_year(self):
        for rec in self:
            if rec.expected_repayment_date:
                rec.fiscal_year = str(rec.expected_repayment_date.year)
            else:
                rec.fiscal_year = False

    def unlink(self):
        for rec in self:
            if rec.payment_request_ids:
                raise UserError(_(
                    "Debt Schedule '%s' cannot be deleted because "
                    "it has %s Payment Request(s) linked to it."
                ) % (rec.debt_service_schedule_id,len(rec.payment_request_ids),))

            # -----------------------------------------------------
            # Delete related encumbrance / commitment entries
            # -----------------------------------------------------

            encumbrances = self.env["account.analytic.line"].search([("debt_schedule_id", "=", rec.id),("is_encumbrance", "=", True),])

            if encumbrances:
                encumbrances.unlink()

        return super().unlink()

    
    def _compute_encumbrance_count(self):
        for rec in self:
            rec.encumbrance_count = self.env["account.analytic.line"].search_count([("debt_schedule_id", "=", rec.id),("is_encumbrance", "=", True),])


    def action_view_encumbrances(self):
        self.ensure_one()

        return {
            "type": "ir.actions.act_window",
            "name": "Commitments",
            "res_model": "account.analytic.line",
            "view_mode": "list,form",
            "domain": [
                ("debt_schedule_id", "=", self.id),
                ("is_encumbrance", "=", True),
            ],
            "context": {"create": False},
        }


    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Debt Schedule",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "debt.schedule.staging",
                "default_upload_type": "schedule",
            },
        }

    def action_download_template(self):
        try:
            import openpyxl
            from openpyxl import Workbook
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        wb = Workbook()
        ws = wb.active
        ws.title = "Debt Schedule Import"

        headers = [
            "Debt Schedule ID",
            "Loan Reference Number",
            "Due Date",
            "Expected Repayment Date",
            "Currency",
            "Due Principal Amount",
            "Due Interest Amount",
            "Due Penalty Amount",
            "Principal Account Code",
            "Interest Account Code",
            "Penalty Account Code",
            "Timestamp",
            "Import Status",
        ]

        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2

        records = self.search([])

        for rec in records:

            ws.cell(row=row, column=1).value = rec.debt_service_schedule_id or ""
            ws.cell(row=row, column=2).value = rec.loan_reference_number or ""
            ws.cell(row=row, column=3).value = rec.due_date or ""
            ws.cell(row=row, column=4).value = rec.expected_repayment_date or ""
            ws.cell(row=row, column=5).value = rec.currency or ""
            ws.cell(row=row, column=6).value = rec.due_principal_amount or 0
            ws.cell(row=row, column=7).value = rec.due_interest_amount or 0
            ws.cell(row=row, column=8).value = rec.due_penalty_amount or 0

            ws.cell(row=row, column=9).value = (
                rec.principal_account_id.code if rec.principal_account_id else ""
            )

            ws.cell(row=row, column=10).value = (
                rec.interest_account_id.code if rec.interest_account_id else ""
            )

            ws.cell(row=row, column=11).value = (
                rec.penalty_account_id.code if rec.penalty_account_id else ""
            )

            ws.cell(row=row, column=12).value = (
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                if rec.timestamp else ""
            )

            ws.cell(row=row, column=13).value = ""

            row += 1
        
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Debt_Schedule_Import.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }


    @api.model
    def _default_penalty_account(self):
        return self.env['account.account'].search([('is_penalty', '=', True)],limit=1)

    @api.model
    def _default_interest_account(self):
        return self.env['account.account'].search([('is_interest', '=', True)],limit=1)  
    
    def _prepare_lak_amounts(self):
        self.ensure_one()

        if not self.currency_id:
            raise ValidationError(_("Currency is missing."))

        company_currency = self.env.company.currency_id

        if self.currency_id == company_currency:
            return {
                "exchange_rate": 1.0,
                "principal_amount_lak": self.due_principal_amount,
                "interest_amount_lak": self.due_interest_amount,
                "penalty_amount_lak": self.due_penalty_amount,
            }

        rate = self.env["res.currency.rate"].search([("currency_id", "=", self.currency_id.id),("name", "<=", self.expected_repayment_date),],order="name desc",limit=1,)

        if not rate:
            raise ValidationError(_("No exchange rate found for %s on %s")% (self.currency, self.expected_repayment_date))

        exchange_rate = rate.inverse_company_rate

        return {
            "exchange_rate": exchange_rate,
            "principal_amount_lak":self.due_principal_amount * exchange_rate,
            "interest_amount_lak":self.due_interest_amount * exchange_rate,
            "penalty_amount_lak":self.due_penalty_amount * exchange_rate,
            }
    
    def action_validate(self):

        for rec in self:
            errors = []

            if not rec.debt_service_schedule_id:
                errors.append("Schedule ID is required")

            if not rec.loan_reference_number:
                errors.append("Loan Reference Number is required")

            if not rec.due_date:
                errors.append("Due Date is required")
            
            if not rec.principal_account_id:
                errors.append("Principle Account is required")
            
            if not rec.interest_account_id:
                errors.append("Interest Account is required")
            
            #if not rec.penalty_account_id:
            #    errors.append("Penalty Account is required")

            # Penalty is optional in Debt Schedule.
            # It may be provided later in Payment Request.
            if rec.due_penalty_amount and rec.due_penalty_amount > 0:
                if not rec.penalty_account_id:
                    errors.append("Penalty Account is required when Debt Schedule contains a penalty amount")

            # Currency Validation
            if not rec.currency_id:
                if not rec.currency:
                    errors.append("Currency is required")
                else:
                    currency = self.env["res.currency"].search([("name", "=", rec.currency.strip())],limit=1,)
                    if not currency:
                        errors.append(f"Currency '{rec.currency}' does not exist")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.currency}' is inactive")
                    else:
                        rec.currency_id = currency.id

            if rec.due_principal_amount < 0:
                errors.append("Principal Amount cannot be negative")

            if rec.due_interest_amount < 0:
                errors.append("Interest Amount cannot be negative")

            if rec.due_penalty_amount < 0:
                errors.append("Penalty Amount cannot be negative")

            if not errors:
                try:
                    converted_vals = rec._prepare_lak_amounts()
                    rec.write(converted_vals)
                except Exception as e:
                    errors.append(str(e))
            if errors:
                 rec.write({
                    'state': 'error',
                    'error_message': '\n'.join(errors)
                })
            else:
                rec.write({
                        'state': 'validated',
                        'error_message': False
                    })
                rec.action_create_commitment(rec)
               
                
    def _validate_budget_lines(self, rec, budget):

        checks = [
            (
                rec.principal_account_id,
                rec.principal_amount_lak,
                "Principal",
            ),
            (
                rec.interest_account_id,
                rec.interest_amount_lak,
                "Interest",
            ),
            (
                rec.penalty_account_id,
                rec.penalty_amount_lak,
                "Penalty",
            ),
        ]

        for account, amount, description in checks:
            if not amount or amount <= 0:
                continue

            if not account:
                return False, (f"{description} Account is not configured.")

            budget_line = budget.budget_line_ids.filtered(
                lambda l:
                    l.segment1
                    and l.segment1.is_debt
                    and l.account_id
                    and l.account_id.id == account.id
            )

            if not budget_line:
                return False, (
                    f"No approved budget found for "
                    f"{description} Account."
                )

            budget_line = budget_line[0]

            if budget_line.balance < amount:
                return False, (
                    f"Insufficient budget for "
                    f"{description}. "
                    f"Available : {budget_line.balance} "
                    f"Required : {amount}"
                )

        return True, False

    def _is_future_repayment_year(self):
        self.ensure_one()

        if not self.expected_repayment_date:
            return False

        return (self.expected_repayment_date.year > fields.Date.today().year)
        
    def _set_error(self, message):
        self.ensure_one()

        self.write({
            "state": "error",
            "error_message": message,
        })

        return False
    
    def action_create_commitment(self, rec):

        Analytic = self.env["account.analytic.line"]

        # ---------------------------------------------------------
        # Prevent duplicate commitment
        # ---------------------------------------------------------

        existing = Analytic.search([
            ("debt_schedule_id", "=", rec.id),
            ("is_encumbrance", "=", True),
        ], limit=1)

        if existing:
            rec.write({
                "state": "error",
                "error_message": _(
                    "Commitment already exists for this Debt Schedule."
                ),
            })
            return False

        # ---------------------------------------------------------
        # Budget validation
        # ---------------------------------------------------------

        valid, budget_result = rec._check_budget_for_schedule()

        if not valid:

            rec.write({
                "state": "error",
                "error_message": budget_result,
            })

            return False

        # budget_result can be:
        #
        #   budget record -> budget exists
        #   False         -> future year and no budget
        #
        budget = budget_result or False

        created_lines = []

        # ---------------------------------------------------------
        # Create commitments atomically
        # ---------------------------------------------------------

        try:

            with self.env.cr.savepoint():

                principal = self._create_encumbrance(
                    rec,
                    budget,
                    rec.principal_amount_lak,
                    rec.principal_account_id,
                    "Principal",
                )

                if principal is False:
                    return False

                if principal is not True:
                    created_lines.append(principal.id)

                interest = self._create_encumbrance(
                    rec,
                    budget,
                    rec.interest_amount_lak,
                    rec.interest_account_id,
                    "Interest",
                )

                if interest is False:
                    return False

                if interest is not True:
                    created_lines.append(interest.id)

                # -------------------------------------------------
                # Penalty
                # -------------------------------------------------

                if (
                    rec.penalty_amount_lak
                    and rec.penalty_amount_lak > 0
                    and rec.penalty_account_id
                ):

                    penalty = self._create_encumbrance(
                        rec,
                        budget,
                        rec.penalty_amount_lak,
                        rec.penalty_account_id,
                        "Penalty",
                    )

                    if penalty is False:
                        return False

                    if penalty is not True:
                        created_lines.append(penalty.id)

        except Exception as e:

            rec.write({
                "state": "error",
                "error_message": str(e),
            })

            return False

        # ---------------------------------------------------------
        # Mark processed
        # ---------------------------------------------------------

        rec.write({
            "analytic_line_ids": [
                (6, 0, created_lines)
            ],
            "state": "processed",
            "error_message": False,
        })

        return True
    
    def _create_encumbrance(
        self,
        rec,
        budget,
        amount,
        account,
        description,
    ):

        if not amount or amount <= 0:
            return True

        if not account:
            rec._set_error(
                _("%s Account is not configured.") % description
            )
            return False

        # ---------------------------------------------------------
        # Mandatory Debt Analytic Account
        # ---------------------------------------------------------

        debt_analytic = self.env[
            "account.analytic.account"
        ].search([
            ("is_debt", "=", True)
        ], limit=1)

        if not debt_analytic:
            rec._set_error(
                _("No analytic account configured with Is Debt enabled.")
            )
            return False

        # ---------------------------------------------------------
        # Base values
        # ---------------------------------------------------------

        vals = {
            "name": (
                f"{description} Commitment - "
                f"{rec.debt_service_schedule_id}"
            ),

            "general_account_id": account.id,

            # Mandatory static debt analytic account
            "x_plan2_id": debt_analytic.id,

            # Optional dimensions
            "x_plan4_id": False,
            "x_plan5_id": False,
            "x_plan6_id": False,

            "date": rec.expected_repayment_date,
            "amount": abs(amount),
            "ref": rec.debt_service_schedule_id,
            "is_encumbrance": True,
            "debt_schedule_id": rec.id,
        }

        # ---------------------------------------------------------
        # Bill Type
        # ---------------------------------------------------------

        debt_bill_type = self.env["bill.type"].search([
            ("bill_type", "=", "debt_repayment")
        ], limit=1)

        if debt_bill_type:
            vals["bill_type_id"] = debt_bill_type.id

        # ---------------------------------------------------------
        # Budget analytic dimensions
        # ---------------------------------------------------------

        if budget:

            budget_lines = budget.budget_line_ids.filtered(
                lambda line:
                    line.segment1
                    and line.segment1.is_debt
                    and line.account_id
                    and line.account_id.id == account.id
            )

            # IMPORTANT:
            # This can legitimately happen for FUTURE YEAR.
            #
            # Budget exists, but matching budget line does not.
            # The schedule is still allowed.
            #
            # Therefore DO NOT do:
            # budget_lines[0]
            #
            # Simply leave optional dimensions empty.

            if budget_lines:

                # Prefer a line with enough balance.
                sufficient_lines = budget_lines.filtered(
                    lambda line: line.balance >= amount
                )

                budget_line = (
                    sufficient_lines[:1]
                    or budget_lines[:1]
                )

                if budget_line:

                    budget_line = budget_line[0]

                    vals.update({
                        "x_plan4_id": (
                            budget_line.segment3.id
                            if budget_line.segment3
                            else False
                        ),
                        "x_plan5_id": (
                            budget_line.segment4.id
                            if budget_line.segment4
                            else False
                        ),
                        "x_plan6_id": (
                            budget_line.segment5.id
                            if budget_line.segment5
                            else False
                        ),
                    })

        # ---------------------------------------------------------
        # Create commitment
        # ---------------------------------------------------------

        return self.env[
            "account.analytic.line"
        ].create(vals)

    def _check_budget_for_schedule(self):
        """
        Returns:
            (True, budget)  -> schedule is allowed
            (False, error)  -> schedule must not be processed

        Rules:

        CURRENT YEAR:
            1. Approved budget is mandatory.
            2. Matching debt budget line is mandatory.
            3. Budget line balance must be sufficient.

        FUTURE YEAR:
            1. No budget:
            -> Allow schedule.
            2. Budget exists but no matching line:
            -> Allow schedule.
            3. Budget exists and matching line exists:
            -> Balance must be sufficient.
            4. Matching line exists but balance is insufficient:
            -> Reject schedule.
        """

        self.ensure_one()

        Budget = self.env["budget.budget"]

        if not self.expected_repayment_date:
            return False, _("Expected Repayment Date is required.")

        today = fields.Date.today()

        is_future_year = (
            self.expected_repayment_date.year > today.year
        )

        # ---------------------------------------------------------
        # Find approved budget
        # ---------------------------------------------------------

        budget = Budget.search([
            ("state", "=", "approved"),
            ("date_from", "<=", self.expected_repayment_date),
            ("date_to", ">=", self.expected_repayment_date),
        ], limit=1)

        # ---------------------------------------------------------
        # Accounts / amounts to check
        # ---------------------------------------------------------

        checks = [
            (
                self.principal_account_id,
                self.principal_amount_lak,
                "Principal",
            ),
            (
                self.interest_account_id,
                self.interest_amount_lak,
                "Interest",
            ),
            (
                self.penalty_account_id,
                self.penalty_amount_lak,
                "Penalty",
            ),
        ]

        # =========================================================
        # CURRENT YEAR
        # =========================================================

        if not is_future_year:

            # Budget is mandatory
            if not budget:
                return False, _("No approved budget found.")

            for account, amount, description in checks:

                if not amount or amount <= 0:
                    continue

                if not account:
                    return False, _(
                        "%s Account is not configured."
                    ) % description

                budget_line = budget.budget_line_ids.filtered(
                    lambda line:
                        line.segment1
                        and line.segment1.is_debt
                        and line.account_id
                        and line.account_id.id == account.id
                )

                # Budget line is mandatory for current year
                if not budget_line:
                    return False, _(
                        "No approved budget line found for "
                        "%s Account %s."
                    ) % (
                        description,
                        account.code,
                    )

                # If multiple lines exist, check whether ANY
                # matching line has sufficient balance.
                sufficient_line = budget_line.filtered(
                    lambda line: line.balance >= amount
                )

                if not sufficient_line:
                    available = max(
                        budget_line.mapped("balance") or [0.0]
                    )

                    return False, _(
                        "Insufficient budget for %s. "
                        "Available: %.2f, Required: %.2f."
                    ) % (
                        description,
                        available,
                        amount,
                    )

            return True, budget

        # =========================================================
        # FUTURE YEAR
        # =========================================================

        # No budget exists.
        # Future schedule is allowed.
        if not budget:
            return True, False

        # Budget exists.
        #
        # Now we only care if a matching budget line exists.
        # If it doesn't exist -> still allow the schedule.
        #
        # If it DOES exist -> balance must be sufficient.

        for account, amount, description in checks:

            if not amount or amount <= 0:
                continue

            if not account:
                return False, _(
                    "%s Account is not configured."
                ) % description

            budget_lines = budget.budget_line_ids.filtered(
                lambda line:
                    line.segment1
                    and line.segment1.is_debt
                    and line.account_id
                    and line.account_id.id == account.id
            )

            # No matching budget line:
            # Future-year schedule is allowed.
            if not budget_lines:
                continue

            # Matching line exists.
            # At least one matching line must have sufficient balance.
            sufficient_line = budget_lines.filtered(
                lambda line: line.balance >= amount
            )

            if not sufficient_line:
                available = max(
                    budget_lines.mapped("balance") or [0.0]
                )

                return False, _(
                    "Insufficient budget for %s. "
                    "Available: %.2f, Required: %.2f."
                ) % (
                    description,
                    available,
                    amount,
                )

        return True, budget