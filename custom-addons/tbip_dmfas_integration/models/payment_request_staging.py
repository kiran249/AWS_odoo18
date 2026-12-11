from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import io
import base64

class PaymentRequestStaging(models.Model):
    _name = 'payment.request.staging'
    _description = 'Payment Request Staging'
    _rec_name = 'payment_request_id'

    _inherit = ['mail.thread', 'mail.activity.mixin']


    debt_service_schedule_id = fields.Char(string="Debt Schedule")

    payment_request_id = fields.Char(string="Payment Request ID",readonly=True,copy=False,index=True,)

    loan_reference_number = fields.Char()

    due_date = fields.Date()

    lender_name = fields.Char(translate=True)

    lender_country = fields.Char()

    lender_address = fields.Char(translate=True)

    lender_bank_name = fields.Char(translate=True)

    lender_bank_branch = fields.Char(translate=True)

    lender_bank_swift_code = fields.Char()

    lender_bank_account_number = fields.Char()

    lender_bank_iban_number = fields.Char()

    currency = fields.Char()

    principal_amount = fields.Monetary()

    interest_amount = fields.Monetary()

    penalty_amount = fields.Monetary()

    total_amount = fields.Monetary(compute="_compute_total_amount",store=True,)

    currency_id = fields.Many2one('res.currency')

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft')

    error_message = fields.Text()

    debt_schedule_id = fields.Many2one('debt.schedule.staging',string='Debt Schedule ID')

    vendor_bill_id = fields.Many2one('account.move',string='Vendor Bill')

    payment_id = fields.Many2one('account.payment',string='Payment')

    partner_id = fields.Many2one('res.partner',string='Supplier')

    vendor_bill_count = fields.Integer(compute='_compute_counts')

    payment_count = fields.Integer(compute='_compute_counts')

    payment_status = fields.Selection(related='vendor_bill_id.payment_state',string='Payment Status',store=True,readonly=True,)

    principal_account_id = fields.Many2one("account.account",string="Principal Account",)

    interest_account_id = fields.Many2one("account.account",string="Interest Account",)

    penalty_account_id = fields.Many2one("account.account",string="Penalty Account",)

    company_currency_id = fields.Many2one("res.currency",default=lambda self: self.env.company.currency_id,)

    exchange_rate = fields.Float(string="Exchange Rate")

    principal_amount_lak = fields.Monetary(string="Principal Amount",currency_field="company_currency_id",)

    interest_amount_lak = fields.Monetary(string="Interest Amount",currency_field="company_currency_id",)

    penalty_amount_lak = fields.Monetary(string="Penalty Amount",currency_field="company_currency_id",)

    total_amount_lak = fields.Monetary(string="Total Amount",currency_field="company_currency_id",)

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

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("payment_request_id"):
                continue

            request_date = vals.get("due_date")

            if not request_date:
                raise ValidationError(_("Due Date is required to generate Payment Request ID."))

            # Convert date string to date object
            request_date = fields.Date.to_date(request_date)

            year = request_date.year

            sequence_code = f"payment.request.staging.{year}"

            sequence = self.env["ir.sequence"].search([("code", "=", sequence_code)],limit=1,)

            if not sequence:
                sequence = self.env["ir.sequence"].create({
                    "name": f"Payment Request {year}",
                    "code": sequence_code,
                    "prefix": f"PR/{year}/",
                    "padding": 5,
                    "company_id": False,
                })

            vals["payment_request_id"] = sequence.next_by_id()

        return super().create(vals_list)

    @api.depends("principal_amount","interest_amount","penalty_amount",)
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = (
                (rec.principal_amount or 0.0)
                + (rec.interest_amount or 0.0)
                + (rec.penalty_amount or 0.0)
            )

    def _compute_counts(self):
        for rec in self:
            rec.vendor_bill_count = 1 if rec.vendor_bill_id else 0
            rec.payment_count = 1 if rec.payment_id else 0

    def _update_lak_amounts(self):
        self.ensure_one()

        if not self.currency_id:
            raise ValidationError(_("Currency is missing."))

        company_currency = self.env.company.currency_id

        # Company currency -> no conversion
        if self.currency_id == company_currency:
            return {
                "exchange_rate": 1.0,
                "principal_amount_lak": self.principal_amount,
                "interest_amount_lak": self.interest_amount,
                "penalty_amount_lak": self.penalty_amount,
                "total_amount_lak": self.total_amount,
            }

        rate = self.env["res.currency.rate"].search([("currency_id", "=", self.currency_id.id),("name", "<=", self.due_date),],order="name desc",limit=1,)
        if not rate:
            raise ValidationError(
                _("No exchange rate found for %s on %s")
                % (
                    self.currency_id.name,
                    self.due_date,
                )
            )

        exchange_rate = rate.inverse_company_rate

        return {
            "exchange_rate": exchange_rate,
            "principal_amount_lak":self.principal_amount * exchange_rate,
            "interest_amount_lak":self.interest_amount * exchange_rate,
            "penalty_amount_lak":self.penalty_amount * exchange_rate,
            "total_amount_lak":self.total_amount * exchange_rate,
            }      
      
    def action_validate(self):

        for rec in self:
            errors = []

            if not rec.debt_service_schedule_id:
                errors.append("Schedule ID is required")

            if not rec.loan_reference_number:
                errors.append("Loan Reference Number is required")

            if not rec.lender_name:
                errors.append("Creditor Name is required")
            
            # -----------------------------------------
            # Currency Validation
            # -----------------------------------------
            if not rec.currency_id:
                if not rec.currency:
                    errors.append("Currency is required")

                else:
                    currency = self.env["res.currency"].search([("name", "=", rec.currency.strip())],limit=1,)
                    if not currency:
                        errors.append(f"Currency '{rec.currency}' does not exist.")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.currency}' is inactive.")
                    else:
                        rec.currency_id = currency.id
                
            if not rec.principal_account_id:
                errors.append("Principle Account is required")
            
            if not rec.interest_account_id:
                errors.append("Interest Account is required")
            
            if not rec.penalty_account_id:
                errors.append("Penalty Account is required")

            calculated_total = (
                rec.principal_amount +
                rec.interest_amount +
                rec.penalty_amount
            )

            if round(calculated_total, 2) != round(rec.total_amount, 2):

                errors.append("Total Amount must equal ""Principal + Interest + Penalty")

            if rec.total_amount <= 0:
                errors.append("Total Amount must be greater than zero")
            
            
            if not errors:
                try:
                    converted_vals = rec._update_lak_amounts()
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

            

    def action_process(self):

        self.state = 'processed'

    def action_view_vendor_bill(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Vendor Bill',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.vendor_bill_id.id,
            'target': 'current',
        }


    def action_view_payment(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Payment',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': self.payment_id.id,
            'target': 'current',
        }

    def _create_payment_request_penalty_commitment(self, debt_schedule):

        self.ensure_one()

        # ---------------------------------------------------------
        # No penalty in Payment Request
        # ---------------------------------------------------------

        if not self.penalty_amount_lak or self.penalty_amount_lak <= 0:
            return True

        if not self.penalty_account_id:
            self.write({
                "state": "error",
                "error_message":
                    "Penalty account is required when Payment Request contains a penalty.",
            })
            return False

        AnalyticLine = self.env["account.analytic.line"]
        Budget = self.env["budget.budget"]

        # ---------------------------------------------------------
        # Check whether penalty commitment already exists
        # ---------------------------------------------------------

        existing_penalty = AnalyticLine.search([
            ("debt_schedule_id", "=", debt_schedule.id),
            ("general_account_id", "=", self.penalty_account_id.id),
            ("is_encumbrance", "=", True),
            ("bill_type_id.bill_type", "=", "debt_repayment"),
        ], limit=1)

        if existing_penalty:
            return True

        # ---------------------------------------------------------
        # Find approved budget
        # ---------------------------------------------------------

        budget = Budget.search([
            ("state", "=", "approved"),
            ("date_from", "<=", self.due_date),
            ("date_to", ">=", self.due_date),
        ], limit=1)

        if not budget:
            self.write({
                "state": "error",
                "error_message":
                    "No approved budget found for Payment Request penalty.",
            })
            return False

        # ---------------------------------------------------------
        # Find budget line for penalty account
        # ---------------------------------------------------------

        budget_line = budget.budget_line_ids.filtered(
            lambda line:
                line.segment1
                and line.segment1.is_debt
                and line.account_id
                and line.account_id.id == self.penalty_account_id.id
        )

        if not budget_line:
            self.write({
                "state": "error",
                "error_message":
                    "No approved budget found for Penalty Account.",
            })
            return False

        budget_line = budget_line[0]

        # ---------------------------------------------------------
        # Check available budget
        # ---------------------------------------------------------

        penalty_amount = self.penalty_amount_lak

        if budget_line.balance < penalty_amount:
            self.write({
                "state": "error",
                "error_message": (
                    "Insufficient budget for Penalty.\n"
                    f"Available : {budget_line.balance}\n"
                    f"Required : {penalty_amount}"
                ),
            })
            return False

        # ---------------------------------------------------------
        # Bill Type
        # ---------------------------------------------------------

        debt_bill_type = self.env["bill.type"].search([("bill_type", "=", "debt_repayment")],limit=1,)

        # ---------------------------------------------------------
        # Create Penalty Encumbrance
        # ---------------------------------------------------------

        analytic = AnalyticLine.create({
            "name": (f"Penalty Encumbrance - "f"{self.debt_service_schedule_id}"),
            "general_account_id":self.penalty_account_id.id,
            "x_plan2_id":budget_line.segment1.id,
            "x_plan4_id":budget_line.segment3.id if budget_line.segment3 else False,
            "x_plan5_id":budget_line.segment4.id if budget_line.segment4 else False,
            "x_plan6_id":budget_line.segment5.id if budget_line.segment5 else False,
            "date":self.due_date,
            "amount":-abs(penalty_amount),
            "ref":self.debt_service_schedule_id,
            "is_encumbrance":True,
            "debt_schedule_id":debt_schedule.id,
            "bill_type_id":debt_bill_type.id if debt_bill_type else False,
        })

        return True

    def _create_vendor_bill_and_payment(self):

        self.ensure_one()

        if self.vendor_bill_id:
            return

        # ---------------------------------------------------
        # Find Related Debt Schedule
        # ---------------------------------------------------

        schedule = self.env['debt.schedule.staging'].search([('debt_service_schedule_id', '=', self.debt_service_schedule_id),('state','=','processed')], limit=1)
        if not schedule:
            self.write({
                'state': 'error',
                'error_message': "Debt Schedule '%s' not found/Processed." % self.debt_service_schedule_id,
            })
            return False
        
        # ---------------------------------------------------
        # Validate Debt Schedule Commitment
        # ---------------------------------------------------

        success, message = self._validate_commitment(schedule)

        if not success:
            self.write({
                "state": "error",
                "error_message": message,
            })
            return False


        # ---------------------------------------------------
        # Payment Request Penalty Commitment
        # ---------------------------------------------------

        penalty_success = self._create_payment_request_penalty_commitment(schedule)

        if not penalty_success:
            return False


        # ---------------------------------------------------
        # Find Lender Staging Record
        # ---------------------------------------------------

        lender = self.env['lender.granter.staging'].search([('legal_name', '=', self.lender_name)], limit=1)

        # ---------------------------------------------------
        # Find Existing Supplier
        # ---------------------------------------------------

        partner = self.env['res.partner'].search([('name', '=', self.lender_name)], limit=1)

        # ---------------------------------------------------
        # Find Organisation (Debt department Account)
        # ---------------------------------------------------

        segment1 = self.env['account.analytic.account'].search([('is_debt', '=', True)], limit=1)

        # ---------------------------------------------------
        # Create Supplier If Missing
        # ---------------------------------------------------

        if not partner:
            vals = {
                'name': self.lender_name,
                'supplier_rank': 1,
            }
            if lender:
                vals.update({
                    'street': lender.address_line1,
                    'street2': lender.address_line2,
                    'city': lender.city,
                    'zip': lender.postal_code,
                    'email': lender.email,
                    'phone': lender.telephone,
                    'mobile': lender.mobile_number,
                    'website': lender.website,
                })

            partner = self.env['res.partner'].create(vals)

        self.partner_id = partner.id

        # ---------------------------------------------------
        # Get/Create Debt Repayment Product
        # ---------------------------------------------------

        product = self.env['product.product'].search([('default_code', '=', 'DEBT_REPAYMENT')], limit=1)

        if not product:

            product = self.env[
                'product.product'
            ].create({
                'name': 'Description',
                'default_code': 'DEBT_REPAYMENT',
                'type': 'service',
                'purchase_ok': True,
                'sale_ok': False,
            })
        

        # ---------------------------------------------------
        # Create Vendor Bill
        # ---------------------------------------------------

        partner_bank = partner.bank_ids[:1] if partner.bank_ids else False

        encumbrance_id = schedule.analytic_line_ids[:1]
        organisation = encumbrance_id.x_plan2_id.id if encumbrance_id and encumbrance_id.x_plan2_id else False
        program = encumbrance_id.x_plan4_id.id if encumbrance_id and encumbrance_id.x_plan4_id else False
        geo_location = encumbrance_id.x_plan5_id.id if encumbrance_id and encumbrance_id.x_plan5_id else False
        source_of_fund = encumbrance_id.x_plan6_id.id if encumbrance_id and encumbrance_id.x_plan6_id else False
        project = encumbrance_id.account_id.id if encumbrance_id and encumbrance_id.account_id else False


        existing_bill = self.env['account.move'].search([
            ('payment_request_id', '=', self.id),
            ('move_type', '=', 'in_invoice'),
            ('state', '!=', 'cancel')
        ], limit=1)

        if existing_bill:

            self.write({
                'vendor_bill_id': existing_bill.id,
                'state': 'processed',
                'error_message': False,
            })

            return existing_bill
    
        bill_type = self.env['bill.type'].search([('bill_type', '=', 'debt_repayment')], limit=1)

        invoice_lines = []

        line_map = [
            (
                "Principal",
                self.principal_amount_lak,
                self.principal_amount,
                self.principal_account_id,
            ),
            (
                "Interest",
                self.interest_amount_lak,
                self.interest_amount,
                self.interest_account_id,
            ),
            (
                "Penalty",
                self.penalty_amount_lak,
                self.penalty_amount,
                self.penalty_account_id,
            ),
        ]

        for label, amount, original_amt, account in line_map:
            if not amount and account:
                continue
            

            invoice_lines.append((0, 0, {
                "product_id": product.id,
                "name": f"{label} - {self.debt_service_schedule_id}",
                "quantity": 1,
                "price_unit": amount,
                "debt_account_id": account.id,
                "tax_ids": [(6, 0, [])],
                "original_currency_id": self.currency_id.id if self.currency_id else False,
                "original_currency_amount": original_amt or 0.0,
            }))
        
        currency_rec = False
        if not self.currency_id:
            currency_rec = self.env['res.currency'].search([("name", "=", "LAK")],limit=1,)
            

        bill = self.env['account.move'].create({

            'move_type': 'in_invoice',

            'partner_id': partner.id,

            'invoice_date': self.due_date,

            #'currency_id': self.currency_id.id if self.currency_id else currency_rec,

            'invoice_origin': self.debt_service_schedule_id,

            'payment_request_id': self.id,

            'debt_schedule_id': schedule.id,

            'ref': self.debt_service_schedule_id,

            'invoice_date_due': self.due_date,

            'bill_type_id': bill_type.id if bill_type else False,

            'is_debt': True,

            'bank_name':
                    partner_bank.bank_id.name
                    if partner_bank and partner_bank.bank_id
                    else lender.bank_name,
                    
            'bank_code':
                    partner_bank.bank_id.bic
                    if partner_bank and partner_bank.bank_id
                    else lender.bank_swift_code,

            'bank_account_number':
                    partner_bank.acc_number
                    if partner_bank else lender.bank_account_number,
            
            'segment1':organisation,
            'segment3': program,
            'segment4': geo_location,
            'segment5': source_of_fund,
            'segment6': project,

            'invoice_line_ids': invoice_lines,
        })

        # ---------------------------------------------------
        # Update Staging Record
        # ---------------------------------------------------
        self.write({
            'vendor_bill_id': bill.id,
            'state': 'processed',
            'error_message': False

        })
        self._create_finance_advisor_activity(bill)
        

    def _create_finance_advisor_activity(self, bill):
        self.ensure_one()

        advisor_id = self.env["ir.config_parameter"].sudo().get_param("tbip_dmfas_integration.finance_advisor_user_id")

        if not advisor_id:
            return

        advisor = self.env["res.users"].browse(int(advisor_id))

        if not advisor.exists():
            return

        bill.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=advisor.id,
            summary=_("Vendor Bill Approval Required"),
            note=_(
                """
                Vendor Bill: %s
                Partner: %s
                Amount: %s

                This vendor bill was automatically generated from a Payment Request.
                Please review and approve.
                """
            ) % (
                bill.name or "",
                bill.partner_id.name or "",
                bill.currency_id.symbol and f"{bill.currency_id.symbol} {bill.amount_total}"
                or bill.amount_total,
            ),
        )

    
    def _validate_commitment(self, debt_schedule):

        AnalyticLine = self.env["account.analytic.line"]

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
        ]

        # ---------------------------------------------------------
        # Principal / Interest
        # ---------------------------------------------------------

        for account, amount, label in checks:

            if not amount or amount <= 0:
                continue

            if not account:
                return False, f"{label} account is not configured."

            original = AnalyticLine.search([
                ("debt_schedule_id", "=", debt_schedule.id),
                ("general_account_id", "=", account.id),
                ("is_encumbrance", "=", True),
            ], order="id", limit=1)

            if not original:
                return False, f"No {label} commitment exists."

            utilised = AnalyticLine.search([
                ("debt_schedule_id", "=", debt_schedule.id),
                ("general_account_id", "=", account.id),
                ("is_encumbrance", "=", True),
                ("id", "!=", original.id),
            ])

            original_amount = abs(original.amount)
            utilised_amount = sum(abs(line.amount) for line in utilised)

            remaining = original_amount - utilised_amount

            if remaining <= 0:
                return False, f"{label} commitment fully utilized."

            if amount > remaining:
                return False, (
                    f"{label} amount exceeds available commitment.\n"
                    f"Remaining : {remaining}\n"
                    f"Requested : {amount}"
                )

        # ---------------------------------------------------------
        # Penalty
        # ---------------------------------------------------------
        #
        # IMPORTANT:
        # Penalty is optional in Debt Schedule.
        #
        # Payment Request may introduce a penalty later.
        #
        # Therefore:
        #   - If Payment Request has no penalty -> nothing to check.
        #   - If Payment Request has penalty AND Debt Schedule
        #     already has penalty commitment -> validate it.
        #   - If Payment Request has penalty BUT Debt Schedule
        #     has no penalty commitment -> it will be created
        #     separately by _create_payment_request_penalty_commitment().
        # ---------------------------------------------------------

        if self.penalty_amount_lak and self.penalty_amount_lak > 0:

            if not self.penalty_account_id:
                return False, "Penalty account is required when Payment Request contains a penalty."

            existing_penalty = AnalyticLine.search([
                ("debt_schedule_id", "=", debt_schedule.id),
                ("general_account_id", "=", self.penalty_account_id.id),
                ("is_encumbrance", "=", True),
            ], order="id", limit=1)

            # If there is no penalty commitment in the Debt Schedule,
            # don't return an error. It will be created now.
            if not existing_penalty:
                return True, False

            utilised = AnalyticLine.search([
                ("debt_schedule_id", "=", debt_schedule.id),
                ("general_account_id", "=", self.penalty_account_id.id),
                ("is_encumbrance", "=", True),
                ("id", "!=", existing_penalty.id),
            ])

            original_amount = abs(existing_penalty.amount)
            utilised_amount = sum(abs(line.amount) for line in utilised)

            remaining = original_amount - utilised_amount

            if remaining <= 0:
                return False, "Penalty commitment fully utilized."

            if self.penalty_amount_lak > remaining:
                return False, (
                    "Penalty amount exceeds available commitment.\n"
                    f"Remaining : {remaining}\n"
                    f"Requested : {self.penalty_amount_lak}"
                )

        return True, False
    
    def _link_debt_schedule(self):
        for rec in self:
            if not rec.debt_service_schedule_id:
                continue

            schedule = self.env["debt.schedule.staging"].search([
                ("debt_service_schedule_id", "=", rec.debt_service_schedule_id)
            ], limit=1)

            rec.debt_schedule_id = schedule.id if schedule else False
    
    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Payment Request",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "payment.request.staging",
                "default_upload_type": "payment_request",
            },
        }
    

    def action_download_template(self):
        try:
            import openpyxl
            from openpyxl import Workbook
        except ImportError:
            raise ValidationError(
                _("openpyxl library is required.")
            )

        wb = Workbook()
        ws = wb.active
        ws.title = "Payment Request Import"

        headers = [
            "Schedule ID",
            "Contract ID",
            "Due Date",
            "Creditor Name",
            "Creditor Country",
            "Creditor Address",
            "Beneficiary Bank Name",
            "Beneficiary Branch",
            "Beneficiary SWIFT",
            "Beneficiary Account No",
            "Beneficiary IBAN",
            "Currency",
            "Principal Amount",
            "Interest Amount",
            "Penalty Amount",
            "Total Amount",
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
            ws.cell(row=row, column=4).value = rec.lender_name or ""
            ws.cell(row=row, column=5).value = rec.lender_country or ""
            ws.cell(row=row, column=6).value = rec.lender_address or ""
            ws.cell(row=row, column=7).value = rec.lender_bank_name or ""
            ws.cell(row=row, column=8).value = rec.lender_bank_branch or ""
            ws.cell(row=row, column=9).value = rec.lender_bank_swift_code or ""
            ws.cell(row=row, column=10).value = rec.lender_bank_account_number or ""
            ws.cell(row=row, column=11).value = rec.lender_bank_iban_number or ""
            ws.cell(row=row, column=12).value = rec.currency or ""
            ws.cell(row=row, column=13).value = rec.principal_amount or 0
            ws.cell(row=row, column=14).value = rec.interest_amount or 0
            ws.cell(row=row, column=15).value = rec.penalty_amount or 0
            ws.cell(row=row, column=16).value = rec.total_amount or 0

            ws.cell(row=row, column=17).value = (
                rec.principal_account_id.code
                if rec.principal_account_id else ""
            )

            ws.cell(row=row, column=18).value = (
                rec.interest_account_id.code
                if rec.interest_account_id else ""
            )

            ws.cell(row=row, column=19).value = (
                rec.penalty_account_id.code
                if rec.penalty_account_id else ""
            )

            ws.cell(row=row, column=20).value = (
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                if rec.timestamp else ""
            )

            ws.cell(row=row, column=21).value = ""

            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Payment_Request_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }