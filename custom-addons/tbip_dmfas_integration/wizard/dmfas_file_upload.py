import base64
import io
import logging
import os
import uuid
from datetime import datetime
import csv
import re

from odoo import models, fields, _
from odoo.exceptions import UserError, ValidationError


_logger = logging.getLogger(__name__)

try:
    import openpyxl
except ImportError:
    openpyxl = None


class IfmisUploadWizard(models.TransientModel):
    _name = 'dmfas.upload.wizard'
    _description = 'File Upload Wizard'

    upload_type = fields.Selection([
        ('lender', 'Lender/Granter'),
        ('schedule', 'Debt Schedules'),
        ('disbursement', 'Disbursement Schedule'),
        ('deposit', 'Deposit Notification'),
        ('payment_request', 'Draft Loan Repayment Bill'),
        
    ], string='Upload Type', required=True)

    upload_file = fields.Binary(string='Excel File')
    file_name = fields.Char(string='File Name')

    state = fields.Selection([("upload", "Upload"),("error", "Error"),],default="upload",)

    error_count = fields.Integer()

    error_file = fields.Binary()

    error_file_name = fields.Char()


    def _convert_to_lak(self, amount, currency, conversion_date):
        company_currency = self.env.company.currency_id

        if currency == company_currency:
            return amount, 1.0

        rate = self.env["res.currency.rate"].search([("currency_id", "=", currency.id),("name", "<=", conversion_date),],order="name desc",limit=1,)

        if not rate:
            raise UserError(_("No exchange rate found for %s on %s")% (currency.name, conversion_date))

        exchange_rate = rate.inverse_company_rate

        return amount * exchange_rate, exchange_rate


    def _prepare_lak_amounts(self,currency_rec,principal_amount,interest_amount,penalty_amount,repayment_date,):

        """
        Convert imported amounts into LAK.
        """

        company_currency = self.env.company.currency_id

        if currency_rec == company_currency:
            return {
                "exchange_rate": 1.0,
                "principal_amount_lak": principal_amount or 0.0,
                "interest_amount_lak": interest_amount or 0.0,
                "penalty_amount_lak": penalty_amount or 0.0,
            }

        rate = self.env["res.currency.rate"].search([("currency_id", "=", currency_rec.id),("name", "<=", repayment_date),],order="name desc",limit=1,)

        if not rate:
            raise ValidationError(_("No exchange rate found for %s on %s")% (currency_rec.name,repayment_date,))

        lak_rate = rate.inverse_company_rate

        return {
            "exchange_rate": lak_rate,
            "principal_amount_lak": (principal_amount or 0.0) * lak_rate,
            "interest_amount_lak": (interest_amount or 0.0) * lak_rate,
            "penalty_amount_lak": (penalty_amount or 0.0) * lak_rate,
        }
    
    # ─────────────────────────────────────────────────────────────────
    #  MAIN UPLOAD ACTION
    # ─────────────────────────────────────────────────────────────────
    def action_upload(self):

        self.ensure_one()

        # ---------------------------------------------------------
        # Basic checks
        # ---------------------------------------------------------

        if not openpyxl:
            raise UserError(_("Python library 'openpyxl' is not installed."))

        if not self.upload_file:
            raise UserError(_("Please upload a file before proceeding."))

        ext, file_data = self._check_file_format()

        # ---------------------------------------------------------
        # Clear previous error result
        # ---------------------------------------------------------

        self.write({
            "error_count": 0,
            "error_file": False,
            "error_file_name": False,
            "state": "upload",
        })

        # ---------------------------------------------------------
        # Read the file (Excel or CSV)
        # ---------------------------------------------------------

        try:
            if ext == ".csv":
                workbook = self._csv_to_workbook(file_data)
            else:
                workbook = openpyxl.load_workbook(io.BytesIO(file_data))
            sheet = workbook.active

        except UserError:
            raise

        except Exception as e:
            _logger.exception("File Upload Failed")
            raise UserError(_("Could not read the uploaded file.\n%s") % str(e))

        # ---------------------------------------------------------
        # Import
        # ---------------------------------------------------------

        try:

            if self.upload_type == "lender":
                return self._import_lender(workbook,sheet,)

            elif self.upload_type == "schedule":
                return self._import_schedule(workbook,sheet,)

            elif self.upload_type == "payment_request":
                return self._import_payment_request(workbook,sheet,)

            elif self.upload_type == "disbursement":
                return self._import_disbursements(workbook,sheet,)

            elif self.upload_type == "deposit":
                return self._import_deposits(workbook,sheet,)

        except ValidationError:
            # Let Odoo show validation errors
            # instead of converting them unnecessarily.
            raise

        except UserError:
            raise

        except Exception as e:
            _logger.exception("DMFAS Excel Import Failed")

            raise UserError(_("Import failed:\n%s") % str(e))

        raise UserError(_("Please select an upload type."))

    def action_download_error_report(self):

        self.ensure_one()

        if not self.error_file:
            raise UserError(_("No validation error report is available."))

        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content?"
                "model=dmfas.upload.wizard"
                "&id=%s"
                "&field=error_file"
                "&filename_field=error_file_name"
                "&download=true"
            ) % self.id,
            "target": "self",
        }

    
    def _generate_import_error_report(self,errors,headers,import_type,):
        """
        Generate a generic Excel validation error report.

        The function is shared by all import types:
            - Lender
            - Debt Schedule
            - Payment Request
            - Disbursement
            - Deposit

        Each validation function only needs to provide
        the errors and original Excel headers.
        """

        import base64
        import io

        try:
            import openpyxl
            from openpyxl.styles import (
                Font, PatternFill, Alignment, Border, Side, Protection
            )
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        wb = openpyxl.Workbook()
        ws = wb.active

        # ---------------------------------------------------------
        # Sheet Name
        # ---------------------------------------------------------

        sheet_names = {
            'lender': 'Lender Errors',
            'schedule': 'Debt Schedule Errors',
            'payment_request': 'Payment Request Errors',
            'disbursement': 'Disbursement Errors',
            'deposit': 'Deposit Errors',
        }

        ws.title = sheet_names.get(import_type,'Import Validation Errors',)

        # ---------------------------------------------------------
        # Title
        # ---------------------------------------------------------

        title_names = {
            'lender': 'Lender / Granter Import Validation Errors',
            'schedule': 'Debt Schedule Import Validation Errors',
            'payment_request': 'Payment Request Import Validation Errors',
            'disbursement': 'Disbursement Schedule Import Validation Errors',
            'deposit': 'Deposit Notification Import Validation Errors',
        }

        title = title_names.get(import_type,'Import Validation Errors',)

        ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=7,)

        title_cell = ws.cell(row=1,column=1,value=title,)

        title_cell.font = Font(bold=True,size=14,color='FFFFFF',)

        title_cell.fill = PatternFill(start_color='C00000',end_color='C00000',fill_type='solid',)

        title_cell.alignment = Alignment(horizontal='center',vertical='center',)

        ws.row_dimensions[1].height = 30

        # ---------------------------------------------------------
        # Summary
        # ---------------------------------------------------------

        ws.cell(row=3,column=1,value='Total Validation Errors:',).font = Font(bold=True,size=11,)

        error_count_cell = ws.cell(row=3,column=2,value=len(errors),)

        error_count_cell.font = Font(bold=True,size=11,color='C00000',)

        # ---------------------------------------------------------
        # Headers
        # ---------------------------------------------------------

        report_headers = [
            '#',
            'Excel Row',
            'Column',
            'Invalid Value',
            'Record',
            'Error',
            'Import Type',
        ]

        header_fill = PatternFill(start_color='4472C4',end_color='4472C4',fill_type='solid',)

        header_font = Font(bold=True,size=11,color='FFFFFF',)

        thin_border = Border(left=Side(style='thin', color='D0D0D0'),right=Side(style='thin', color='D0D0D0'),top=Side(style='thin', color='D0D0D0'),bottom=Side(style='thin', color='D0D0D0'),)

        for col_index, header in enumerate(report_headers,start=1):

            cell = ws.cell(row=5,column=col_index,value=header,)

            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(
                horizontal='center',
                vertical='center',
            )
            cell.border = thin_border

        # ---------------------------------------------------------
        # Error Rows
        # ---------------------------------------------------------

        error_fill = PatternFill(
            start_color='FFF2CC',
            end_color='FFF2CC',
            fill_type='solid',
        )

        alternate_fill = PatternFill(
            start_color='F2F2F2',
            end_color='F2F2F2',
            fill_type='solid',
        )

        for index, error in enumerate(errors, start=1):

            excel_row = 5 + index

            values = [
                index,
                error.get('excel_row', ''),
                error.get('column', ''),
                error.get('value', ''),
                error.get('record', ''),
                error.get('error', ''),
                import_type,
            ]

            for column_index, value in enumerate(values,start=1):

                cell = ws.cell(
                    row=excel_row,
                    column=column_index,
                    value=value,
                )

                cell.border = thin_border
                cell.alignment = Alignment(
                    vertical='top',
                    wrap_text=True,
                )

            # Highlight invalid value

            value_cell = ws.cell(
                row=excel_row,
                column=4,
            )

            value_cell.fill = error_fill

            # Alternate row background

            if index % 2 == 0:

                for column_index in range(1, 8):

                    cell = ws.cell(
                        row=excel_row,
                        column=column_index,
                    )

                    if column_index != 4:
                        cell.fill = alternate_fill

        # ---------------------------------------------------------
        # Add original Excel headers
        # ---------------------------------------------------------

        original_start_row = 7 + len(errors)

    
        # ---------------------------------------------------------
        # Formatting
        # ---------------------------------------------------------

        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 12
        ws.column_dimensions['C'].width = 30
        ws.column_dimensions['D'].width = 25
        ws.column_dimensions['E'].width = 30
        ws.column_dimensions['F'].width = 60
        ws.column_dimensions['G'].width = 25

        ws.freeze_panes = 'A6'

        ws.auto_filter.ref = (
            f'A5:G{5 + len(errors)}'
        )

        # ---------------------------------------------------------
        # Generate Binary File
        # ---------------------------------------------------------

        output = io.BytesIO()

        wb.save(output)

        output.seek(0)

        return base64.b64encode(output.getvalue())
    

    def _import_payment_request(self, workbook, sheet):

        PaymentRequest = self.env["debt.commitment.payment.request"]
        Currency = self.env["res.currency"]
        Account = self.env["account.account"]
        DebtSchedule = self.env["debt.commitment.schedule"]

        # =========================================================
        # Original Excel headers
        # =========================================================

        headers = [str(cell.value).strip() if cell.value is not None else '' for cell in sheet[1]]

        # =========================================================
        # Validation containers
        # =========================================================

        errors = []
        validated_rows = []

        # =========================================================
        # PASS 1
        #
        # Validate EVERY row first.
        #
        # IMPORTANT:
        # No database create/write here.
        # =========================================================

        for row_no, row in enumerate(sheet.iter_rows(min_row=2,values_only=True,),start=2):

            # -----------------------------------------------------
            # Ignore completely blank rows
            # -----------------------------------------------------

            if not any(row):
                continue

            # -----------------------------------------------------
            # Read Excel columns
            # -----------------------------------------------------

            schedule_id = row[0]
            contract_id = row[1]
            due_date = row[2]
            creditor_name = row[3]
            creditor_country = row[4]
            creditor_address = row[5]
            bank_name = row[6]
            branch = row[7]
            swift = row[8]
            account_no = row[9]
            iban = row[10]
            currency = row[11]
            principal = row[12]
            interest = row[13]
            penalty = row[14]
            total = row[15]
            principal_code = row[16]
            interest_code = row[17]
            penalty_code = row[18]
            #timestamp = row[19]

            row_errors = []

            # ---------------------------------------------------------
            # Check existing record
            # ---------------------------------------------------------

            existing_payment = False

            if schedule_id:
                existing_payment = PaymentRequest.search([("debt_service_schedule_id","=",str(schedule_id).strip(),)],limit=1,)

                # Already processed/validated.
                # Do not update and do not report an error.
                if existing_payment and existing_payment.state in ("validated","processed",):
                    continue

            # =====================================================
            # Mandatory Fields
            # =====================================================

            if not schedule_id:
                row_errors.append({
                    "column": "Schedule ID",
                    "value": "",
                    "error": "Missing Schedule ID",
                })

            if not contract_id:
                row_errors.append({
                    "column": "Contract ID",
                    "value": "",
                    "error": "Missing Contract ID",
                })

            if not due_date:
                row_errors.append({
                    "column": "Due Date",
                    "value": "",
                    "error": "Missing Due Date",
                })

            if not creditor_name:
                row_errors.append({
                    "column": "Creditor Name",
                    "value": "",
                    "error": "Missing Creditor Name",
                })

            # =====================================================
            # Currency Validation
            # =====================================================

            currency_rec = False
            lak_values = {}

            if not currency:

                row_errors.append({
                    "column": "Currency",
                    "value": "",
                    "error": "Currency is required",
                })

            else:

                currency_rec = Currency.search([("name","=",str(currency).strip(),)],limit=1,)

                if not currency_rec:
                    row_errors.append({
                        "column": "Currency",
                        "value": currency,
                        "error": (
                            f"Currency '{currency}' "
                            "does not exist"
                        ),
                    })

                elif not currency_rec.active:
                    row_errors.append({
                        "column": "Currency",
                        "value": currency,
                        "error": (
                            f"Currency '{currency}' "
                            "is inactive"
                        ),
                    })

                elif due_date:

                    # -------------------------------------------------
                    # Calculate converted amounts using the rate
                    # applicable to the Payment Request Due Date.
                    #
                    # This is validation only.
                    # Nothing is written to the database here.
                    # -------------------------------------------------

                    try:

                        lak_values = self._prepare_lak_amounts(
                            currency_rec,
                            principal,
                            interest,
                            penalty,
                            due_date,
                        )

                    except Exception as e:

                        row_errors.append({
                            "column": "Currency / Exchange Rate",
                            "value": currency,
                            "error": str(e),
                        })

            # =====================================================
            # Amount Validation
            # =====================================================

            principal_value = principal or 0.0
            interest_value = interest or 0.0
            penalty_value = penalty or 0.0
            total_value = total or 0.0

            # -----------------------------------------------------
            # Principal
            # -----------------------------------------------------

            try:
                principal_value = float(principal_value)
            except (ValueError, TypeError):

                row_errors.append({
                    "column": "Principal Amount",
                    "value": principal,
                    "error": "Principal Amount must be a number",
                })

                principal_value = 0.0

            # -----------------------------------------------------
            # Interest
            # -----------------------------------------------------

            try:
                interest_value = float(interest_value)
            except (ValueError, TypeError):

                row_errors.append({
                    "column": "Interest Amount",
                    "value": interest,
                    "error": "Interest Amount must be a number",
                })

                interest_value = 0.0

            # -----------------------------------------------------
            # Penalty
            # -----------------------------------------------------

            try:
                penalty_value = float(penalty_value)
            except (ValueError, TypeError):

                row_errors.append({
                    "column": "Penalty Amount",
                    "value": penalty,
                    "error": "Penalty Amount must be a number",
                })

                penalty_value = 0.0

            # -----------------------------------------------------
            # Total
            # -----------------------------------------------------

            try:
                total_value = float(total_value)
            except (ValueError, TypeError):

                row_errors.append({
                    "column": "Total Amount",
                    "value": total,
                    "error": "Total Amount must be a number",
                })

                total_value = 0.0

            # -----------------------------------------------------
            # Negative amounts
            # -----------------------------------------------------

            if principal_value < 0:

                row_errors.append({
                    "column": "Principal Amount",
                    "value": principal_value,
                    "error": "Principal Amount cannot be negative",
                })

            if interest_value < 0:

                row_errors.append({
                    "column": "Interest Amount",
                    "value": interest_value,
                    "error": "Interest Amount cannot be negative",
                })

            if penalty_value < 0:

                row_errors.append({
                    "column": "Penalty Amount",
                    "value": penalty_value,
                    "error": "Penalty Amount cannot be negative",
                })

            # -----------------------------------------------------
            # Total must be greater than zero
            # -----------------------------------------------------

            if total_value <= 0:

                row_errors.append({
                    "column": "Total Amount",
                    "value": total_value,
                    "error": "Total Amount must be greater than zero",
                })

            # -----------------------------------------------------
            # Total = Principal + Interest + Penalty
            # -----------------------------------------------------

            calculated_total = (
                principal_value
                + interest_value
                + penalty_value
            )

            if round(calculated_total, 2) != round(total_value, 2):

                row_errors.append({
                    "column": "Total Amount",
                    "value": total_value,
                    "error": (
                        "Total Amount must equal "
                        "Principal + Interest + Penalty"
                    ),
                })

            # =====================================================
            # Principal Account
            # =====================================================

            principal_account = False

            if principal_code:
                principal_account = Account.search([("code","=",str(principal_code).strip(),)],limit=1,)

                if not principal_account:
                    row_errors.append({
                        "column": "Principal Account",
                        "value": principal_code,
                        "error": "Principal Account Not Found",
                    })

            else:
                row_errors.append({
                    "column": "Principal Account",
                    "value": "",
                    "error": "Principal Account is required",
                })

            # =====================================================
            # Interest Account
            # =====================================================

            interest_account = False

            if interest_code:

                interest_account = Account.search([("code","=",str(interest_code).strip(),)],limit=1,)

                if not interest_account:

                    row_errors.append({
                        "column": "Interest Account",
                        "value": interest_code,
                        "error": "Interest Account Not Found",
                    })

            else:

                row_errors.append({
                    "column": "Interest Account",
                    "value": "",
                    "error": "Interest Account is required",
                })

            # =====================================================
            # Penalty Account
            # =====================================================

            penalty_account = False

            if penalty_code:

                penalty_account = Account.search([("code","=",str(penalty_code).strip(),)],limit=1,)

                if not penalty_account:

                    row_errors.append({
                        "column": "Penalty Account",
                        "value": penalty_code,
                        "error": "Penalty Account Not Found",
                    })

            else:

                row_errors.append({
                    "column": "Penalty Account",
                    "value": "",
                    "error": "Penalty Account is required",
                })

            # =====================================================
            # Debt Schedule Validation
            #
            # Payment Request must belong to an existing
            # Debt Schedule.
            # =====================================================

            debt_schedule = False

            if schedule_id:

                debt_schedule = DebtSchedule.search([("debt_service_schedule_id","=",str(schedule_id).strip(),)],limit=1,)

                if not debt_schedule:

                    row_errors.append({
                        "column": "Schedule ID",
                        "value": schedule_id,
                        "error": (
                            "Debt Schedule with this "
                            "Schedule ID does not exist"
                        ),
                    })

            # =====================================================
            # Collect Row Errors
            # =====================================================

            if row_errors:

                for row_error in row_errors:

                    errors.append({
                        "excel_row": row_no,
                        "column": row_error["column"],
                        "value": row_error["value"],
                        "record": (
                            schedule_id
                            or contract_id
                            or ""
                        ),
                        "error": row_error["error"],
                    })

                continue

            # =====================================================
            # Prepare Values
            #
            # IMPORTANT:
            # Still NO database write.
            # =====================================================

            vals = {

                "loan_reference_number": contract_id,
                "due_date": due_date,
                "lender_name": creditor_name,
                "lender_country": creditor_country,
                "lender_address": creditor_address,
                "lender_bank_name": bank_name,
                "lender_bank_branch": branch,
                "lender_bank_swift_code": swift,
                "lender_bank_account_number": account_no,
                "lender_bank_iban_number": iban,
                "currency": currency,
                "currency_id": currency_rec.id,
                "principal_amount": principal_value,
                "interest_amount": interest_value,
                "penalty_amount": penalty_value,
                "total_amount": total_value,
                "principal_account_id": (principal_account.id if principal_account else False),
                "interest_account_id": (interest_account.id if interest_account else False),
                "penalty_account_id": (penalty_account.id if penalty_account else False),
                #"timestamp": timestamp,
                "state": "draft",
                "error_message": False,

                # ---------------------------------------------
                # Converted amounts
                # ---------------------------------------------

                "principal_amount_lak": (lak_values.get("principal_amount_lak",0.0,)),
                "interest_amount_lak": (lak_values.get("interest_amount_lak",0.0,)),
                "penalty_amount_lak": (lak_values.get("penalty_amount_lak",0.0,)),
                "exchange_rate": (lak_values.get("exchange_rate",1.0,)),
            }

            # =====================================================
            # Store Validated Row
            # =====================================================

            validated_rows.append({

                "schedule_id": schedule_id,
                "vals": vals,

            })

        # =========================================================
        # IMPORTANT
        #
        # If ONE OR MORE errors exist:
        #
        # DO NOT IMPORT ANY RECORD.
        # =========================================================

        if errors:

            error_file = self._generate_import_error_report(errors=errors,headers=headers,import_type="payment_request",)

            self.write({
                "error_count": len(errors),
                "error_file": error_file,
                "error_file_name": (
                    "Payment_Request_Import_Errors.xlsx"
                ),
                "state": "error",
            })

            return {
                "type": "ir.actions.act_window",
                "res_model": "dmfas.upload.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # =========================================================
        # PASS 2
        #
        # Only reached when ALL rows are valid.
        #
        # Now create/update database records.
        # =========================================================

        imported_count = 0

        for item in validated_rows:

            schedule_id = item["schedule_id"]
            vals = item["vals"]

            # -----------------------------------------------------
            # Search existing Payment Request
            # -----------------------------------------------------

            payment_request = PaymentRequest.search([("debt_service_schedule_id","=",schedule_id,)],limit=1,)

            # -----------------------------------------------------
            # Update existing record
            # -----------------------------------------------------

            if payment_request:
                payment_request.write(vals)

            # -----------------------------------------------------
            # Create new record
            # -----------------------------------------------------

            else:
                vals.update({

                    "debt_service_schedule_id": schedule_id,
                    "state": "draft",
                })

                payment_request = PaymentRequest.create(vals)

            # -----------------------------------------------------
            # Link Debt Schedule
            #
            # Do this ONLY after the payment request has been
            # successfully created/updated.
            # -----------------------------------------------------

            payment_request._link_debt_schedule()

            imported_count += 1

        # =========================================================
        # Success
        # =========================================================

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {

                "title": _("Import Successful"),

                "message": _(
                    "%s payment request record(s) "
                    "imported successfully."
                ) % imported_count,

                "type": "success",

                "sticky": False,
            },
        }    

    def _import_disbursements(self, workbook, sheet):

        Currency = self.env["res.currency"]
        Account = self.env["account.account"]
        Disbursement = self.env["debt.commitment.disbursement.schedule"]

        # =========================================================
        # Original Excel headers
        # =========================================================

        headers = [str(cell.value).strip() if cell.value is not None else '' for cell in sheet[1]]

        # =========================================================
        # Validation containers
        # =========================================================

        errors = []
        validated_rows = []

        # =========================================================
        # PASS 1
        #
        # Validate ALL rows first.
        #
        # IMPORTANT:
        # No database create/write is performed here.
        # =========================================================

        for row_no, row in enumerate(sheet.iter_rows(min_row=2,values_only=True,),start=2,):

            # -----------------------------------------------------
            # Ignore completely blank rows
            # -----------------------------------------------------

            if not any(row):
                continue

            # -----------------------------------------------------
            # Read Excel columns
            # -----------------------------------------------------

            source_type = row[0]
            source_reference = row[1]
            disbursement_id = row[2]
            disbursement_seq = row[3]
            disbursement_year = row[4]
            disbursement_month = row[5]
            currency = row[6]
            amount = row[7]
            account_code = row[8]
            #timestamp = row[9]

            row_errors = []

            # ---------------------------------------------------------
            # Check existing record
            # ---------------------------------------------------------

            existing_disbursement = False

            if disbursement_id:
                existing_disbursement = Disbursement.search([("disbursement_ref_number","=",str(disbursement_id).strip(),)],limit=1,)

                # Already processed/validated.
                # Do not update and do not report an error.
                if existing_disbursement and existing_disbursement.state in ("validated","processed",):
                    continue

            # =====================================================
            # Mandatory / Basic Validation
            # =====================================================

            # -----------------------------------------------------
            # Disbursement ID
            # -----------------------------------------------------

            if not disbursement_id:

                row_errors.append({
                    "column": "Disbursement ID",
                    "value": "",
                    "error": "Missing Disbursement ID",
                })

            # -----------------------------------------------------
            # Source Reference
            # -----------------------------------------------------

            if not source_reference:

                row_errors.append({
                    "column": "Source Reference",
                    "value": "",
                    "error": "Missing Source Reference",
                })

            # -----------------------------------------------------
            # Source Type
            # -----------------------------------------------------

            if source_type not in ("LOAN", "GRANT"):

                row_errors.append({
                    "column": "Source Type",
                    "value": source_type or "",
                    "error": "Source Type must be LOAN or GRANT",
                })

            # -----------------------------------------------------
            # Currency
            # -----------------------------------------------------

            currency_rec = False

            if not currency:

                row_errors.append({
                    "column": "Currency",
                    "value": "",
                    "error": "Missing Currency",
                })

            else:

                currency_rec = Currency.search([("name","=",str(currency).strip(),)],limit=1,)

                if not currency_rec:
                    row_errors.append({
                        "column": "Currency",
                        "value": currency,
                        "error": (
                            f"Currency '{currency}' "
                            "does not exist"
                        ),
                    })

                elif not currency_rec.active:
                    row_errors.append({
                        "column": "Currency",
                        "value": currency,
                        "error": (
                            f"Currency '{currency}' "
                            "is inactive"
                        ),
                    })

            # =====================================================
            # Account Validation
            # =====================================================

            account = False

            if account_code:

                account = Account.with_context(show_parent_account=True).search([("code","=",str(account_code).strip(),)],limit=1,)

                if not account:

                    row_errors.append({
                        "column": "Account Code",
                        "value": account_code,
                        "error": "Account Not Found",
                    })

            else:

                row_errors.append({
                    "column": "Account Code",
                    "value": "",
                    "error": "Account Code is required",
                })

            # =====================================================
            # Amount Validation
            # =====================================================

            if amount is None or amount == "":

                row_errors.append({
                    "column": "Amount",
                    "value": "",
                    "error": "Amount is required",
                })

            else:

                try:

                    amount_value = float(amount)

                    if amount_value < 0:

                        row_errors.append({
                            "column": "Amount",
                            "value": amount,
                            "error": "Amount cannot be negative",
                        })

                except (ValueError, TypeError):

                    row_errors.append({
                        "column": "Amount",
                        "value": amount,
                        "error": "Amount must be a valid number",
                    })

            # =====================================================
            # Disbursement Year Validation
            # =====================================================

            if not disbursement_year:

                row_errors.append({
                    "column": "Disbursement Year",
                    "value": "",
                    "error": "Disbursement Year is required",
                })

            # =====================================================
            # Disbursement Month Validation
            # =====================================================

            if not disbursement_month:

                row_errors.append({
                    "column": "Disbursement Month",
                    "value": "",
                    "error": "Disbursement Month is required",
                })

            # =====================================================
            # Store Row Errors
            # =====================================================

            if row_errors:

                for row_error in row_errors:

                    errors.append({
                        "excel_row": row_no,
                        "column": row_error["column"],
                        "value": row_error["value"],
                        "record": (
                            disbursement_id
                            or source_reference
                            or ""
                        ),
                        "error": row_error["error"],
                    })

                continue

            # =====================================================
            # Prepare Values
            #
            # IMPORTANT:
            # Still NO database write.
            # =====================================================

            vals = {
                "disbursement_source": source_type,
                "source_reference_number": source_reference,
                "disbursement_ref_number": disbursement_id,
                "disbursement_sequence": disbursement_seq,
                "disbursement_year": (str(disbursement_year) if disbursement_year else False),
                "disbursement_month": disbursement_month,
                "disbursement_currency": currency,
                "currency_id": currency_rec.id,
                "disbursement_amount": (float(amount) if amount else 0.0),
                "account_id": account.id,
                #"time_stamp": timestamp,
                "state": "draft",
                "error_message": False,
            }

            validated_rows.append({
                "disbursement_id": disbursement_id,
                "vals": vals,
            })

        # =========================================================
        # STOP IMPORT IF ANY ERROR EXISTS
        #
        # Even ONE error means:
        #
        # NO records are created
        # NO records are updated
        # =========================================================

        if errors:

            error_file = self._generate_import_error_report(errors=errors,headers=headers,import_type="disbursement",)

            self.write({
                "error_count": len(errors),
                "error_file": error_file,
                "error_file_name": (
                    "Disbursement_Import_Errors.xlsx"
                ),
                "state": "error",
            })

            return {
                "type": "ir.actions.act_window",
                "res_model": "dmfas.upload.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # =========================================================
        # PASS 2
        #
        # Only reached when EVERY row is valid.
        #
        # Now perform database create/update.
        # =========================================================

        imported_count = 0

        for item in validated_rows:

            vals = item["vals"]

            # -----------------------------------------------------
            # Find existing disbursement
            # -----------------------------------------------------

            disbursement = Disbursement.search([("disbursement_ref_number","=",item["disbursement_id"],)],limit=1,)

            # -----------------------------------------------------
            # Update existing record
            # -----------------------------------------------------

            if disbursement:
                disbursement.write(vals)

            # -----------------------------------------------------
            # Create new record
            # -----------------------------------------------------

            else:

                vals["state"] = "draft"
                Disbursement.create(vals)

            imported_count += 1

        # =========================================================
        # SUCCESS
        # =========================================================

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Import Successful"),
                "message": _(
                    "%s disbursement record(s) "
                    "imported successfully."
                ) % imported_count,
                "type": "success",
                "sticky": False,
            },
        }
    
    
    def _import_deposits(self, workbook, sheet):

        Deposit = self.env["debt.commitment.deposit.notification"]
        Currency = self.env["res.currency"]

        # =========================================================
        # Read original Excel headers
        # =========================================================

        headers = [str(cell.value).strip() if cell.value is not None else '' for cell in sheet[1]]

        # =========================================================
        # Validation containers
        # =========================================================

        errors = []
        validated_rows = []

        # =========================================================
        # PASS 1
        #
        # Validate EVERY row first.
        #
        # IMPORTANT:
        # No create/write operation happens here.
        # =========================================================

        for row_no, row in enumerate(sheet.iter_rows(min_row=2,values_only=True,),start=2,):

            # -----------------------------------------------------
            # Ignore completely blank rows
            # -----------------------------------------------------

            if not any(row):
                continue

            # -----------------------------------------------------
            # Read Excel columns
            # -----------------------------------------------------

            source_type = row[0]
            source_ref = row[1]
            disbursement_id = row[2]
            disbursement_seq = row[3]
            deposit_bank_account = row[4]
            bank_deposit_ref = row[5]
            deposit_date = row[6]
            deposit_currency = row[7]
            deposit_amount = row[8]
            #timestamp = row[9]

            # -----------------------------------------------------
            # Row-level error container
            # -----------------------------------------------------

            row_errors = []

            # ---------------------------------------------------------
            # Check existing record
            # ---------------------------------------------------------

            existing_deposit = False

            if disbursement_id:
                existing_deposit = Deposit.search([("disbursement_ref_number","=",str(disbursement_id).strip(),)],limit=1,)

                # Already processed/validated.
                # Do not update and do not report an error.
                if existing_deposit and existing_deposit.state in ("validated","processed",):
                    continue

            # =====================================================
            # Source Type
            # =====================================================

            if not source_type:

                row_errors.append({
                    "column": "Source Type",
                    "value": "",
                    "error": "Missing Source Type",
                })

            elif str(source_type).strip().upper() not in (
                "LOAN",
                "GRANT",
            ):

                row_errors.append({
                    "column": "Source Type",
                    "value": source_type,
                    "error": "Source Type must be LOAN or GRANT",
                })

            # =====================================================
            # Source Reference
            # =====================================================

            if not source_ref:

                row_errors.append({
                    "column": "Source Reference",
                    "value": "",
                    "error": "Missing Source Reference",
                })

            # =====================================================
            # Disbursement ID
            # =====================================================

            if not disbursement_id:

                row_errors.append({
                    "column": "Disbursement ID",
                    "value": "",
                    "error": "Missing Disbursement ID",
                })

            # =====================================================
            # Deposit Currency
            # =====================================================

            currency = False

            if not deposit_currency:

                row_errors.append({
                    "column": "Deposit Currency",
                    "value": "",
                    "error": "Missing Currency",
                })

            else:

                currency = Currency.search([("name","=",str(deposit_currency).strip(),)],limit=1,)

                if not currency:

                    row_errors.append({
                        "column": "Deposit Currency",
                        "value": deposit_currency,
                        "error": (
                            f"Currency '{deposit_currency}' "
                            "does not exist"
                        ),
                    })

                elif not currency.active:

                    row_errors.append({
                        "column": "Deposit Currency",
                        "value": deposit_currency,
                        "error": (
                            f"Currency '{deposit_currency}' "
                            "is inactive"
                        ),
                    })

            # =====================================================
            # Deposit Date
            # =====================================================

            if not deposit_date:

                row_errors.append({
                    "column": "Deposit Date",
                    "value": "",
                    "error": "Missing Deposit Date",
                })

            # =====================================================
            # Deposit Amount
            # =====================================================

            if deposit_amount in (None, ""):

                row_errors.append({
                    "column": "Deposit Amount",
                    "value": "",
                    "error": "Missing Deposit Amount",
                })

            else:

                try:

                    deposit_amount = float(deposit_amount)

                    if deposit_amount < 0:

                        row_errors.append({
                            "column": "Deposit Amount",
                            "value": deposit_amount,
                            "error": (
                                "Deposit Amount cannot be negative"
                            ),
                        })

                except (ValueError, TypeError):

                    row_errors.append({
                        "column": "Deposit Amount",
                        "value": deposit_amount,
                        "error": (
                            "Invalid Deposit Amount. "
                            "Expected a numeric value"
                        ),
                    })

            # =====================================================
            # Collect row errors
            # =====================================================

            if row_errors:

                for row_error in row_errors:

                    errors.append({
                        "excel_row": row_no,
                        "column": row_error["column"],
                        "value": row_error["value"],
                        "record": (
                            disbursement_id
                            or source_ref
                            or ""
                        ),
                        "error": row_error["error"],
                    })

                # IMPORTANT:
                # Do not prepare/import this row.
                continue

            # =====================================================
            # Prepare values
            #
            # IMPORTANT:
            # Still NO database write.
            # =====================================================

            vals = {
                "disbursement_source": source_type,
                "source_reference_number": source_ref,
                "disbursement_ref_number": disbursement_id,
                "disbursement_seq": disbursement_seq,
                "deposit_bank_account": deposit_bank_account,
                "bank_deposit_reference": bank_deposit_ref,
                "deposit_date": deposit_date,
                "deposit_currency": deposit_currency,
                "deposit_amount": deposit_amount or 0.0,
                "currency_id": currency.id,
                #"timestamp": timestamp,
                "state": "draft",
                "error_message": False,
            }

            # -----------------------------------------------------
            # Store validated row in memory
            # -----------------------------------------------------

            validated_rows.append({
                "disbursement_id": disbursement_id,
                "vals": vals,
            })

        # =========================================================
        # STOP IMPORT IF ANY ERROR EXISTS
        #
        # Even ONE validation error means:
        #
        #     DO NOT CREATE ANY RECORD
        #     DO NOT UPDATE ANY RECORD
        # =========================================================

        if errors:

            error_file = self._generate_import_error_report(errors=errors,headers=headers,import_type="deposit",)

            # -----------------------------------------------------
            # Count affected Excel rows
            # -----------------------------------------------------

            error_rows = len(set(error["excel_row"] for error in errors))

            # -----------------------------------------------------
            # Save error information in wizard
            # -----------------------------------------------------

            self.write({
                "error_count": error_rows,
                "error_file": error_file,
                "error_file_name": (
                    "Deposit_Import_Errors.xlsx"
                ),
                "state": "error",
            })

            # -----------------------------------------------------
            # Reopen wizard
            # -----------------------------------------------------

            return {
                "type": "ir.actions.act_window",
                "res_model": "dmfas.upload.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # =========================================================
        # PASS 2
        #
        # Reached ONLY when ALL rows are valid.
        # =========================================================

        imported_count = 0

        for item in validated_rows:

            vals = item["vals"]

            # -----------------------------------------------------
            # Find existing deposit notification
            # -----------------------------------------------------

            record = Deposit.search([("disbursement_ref_number","=",item["disbursement_id"],)],limit=1,)

            # -----------------------------------------------------
            # Update existing record
            # -----------------------------------------------------

            if record:
                record.write(vals)

            # -----------------------------------------------------
            # Create new record
            # -----------------------------------------------------

            else:

                vals["state"] = "draft"

                Deposit.create(vals)

            imported_count += 1

        # =========================================================
        # SUCCESS
        # =========================================================

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Import Successful"),
                "message": _(
                    "%s deposit notification record(s) "
                    "imported successfully."
                ) % imported_count,
                "type": "success",
                "sticky": False,
            },
        }    

    def action_download_template(self):


        self.ensure_one()

        module_path = os.path.dirname(os.path.dirname(__file__))

        template_map = {
            "lender": "lender_granter_template.xlsx",
            "schedule": "debt_schedule_template.xlsx",
            "payment_request": "payment_request_template.xlsx",
            "deposit": "deposit_template.xlsx",
            "disbursement": "disbursement_template.xlsx",
        }

        file_name = template_map.get(self.upload_type)

        if not file_name:
            raise UserError(_("Please select Upload Type."))

        file_path = os.path.join(
            module_path,
            "static",
            "templates",
            file_name,
        )

        if not os.path.exists(file_path):
            raise UserError(_("Template not found."))

        with open(file_path, "rb") as f:
            file_data = f.read()

        attachment = self.env["ir.attachment"].create({
            "name": file_name,
            "type": "binary",
            "datas": base64.b64encode(file_data),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }
    

    def action_back_to_upload(self):

        self.write({
            "state": "upload",
            "error_count": 0,
            "error_file": False,
            "error_file_name": False,
            "upload_file": False,
            "file_name": False,
        })

        return {

            "type": "ir.actions.act_window",
            "res_model": "dmfas.upload.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


    def _import_schedule(self, workbook, sheet):

        Account = self.env["account.account"]
        Currency = self.env["res.currency"]
        DebtSchedule = self.env["debt.commitment.schedule"]

        # =========================================================
        # Read original Excel headers
        # =========================================================

        headers = [str(cell.value).strip() if cell.value is not None else '' for cell in sheet[1]]

        # =========================================================
        # Validation Containers
        # =========================================================

        errors = []
        validated_rows = []

        for row_no, row in enumerate(sheet.iter_rows(min_row=2,values_only=True,),start=2):

            # -----------------------------------------------------
            # Ignore completely blank rows
            # -----------------------------------------------------

            if not any(row):
                continue
            
            debt_schedule_id = row[0]
            loan_reference = row[1]
            due_date = row[2]
            expected_date = row[3]
            currency = row[4]
            principal_amount = row[5]
            interest_amount = row[6]
            penalty_amount = row[7]
            principal_code = row[8]
            interest_code = row[9]
            penalty_code = row[10]
            #timestamp = row[11]

            row_errors = []

            # ---------------------------------------------------------
            # Check existing record
            # ---------------------------------------------------------

            existing_schedule = False

            if debt_schedule_id:
                existing_schedule = DebtSchedule.search([("debt_service_schedule_id","=",str(debt_schedule_id).strip(),)],limit=1,)

                # Already processed/validated.
                # Do not update and do not report an error.
                if existing_schedule and existing_schedule.state in ("validated","processed",):
                    continue

            # -----------------------------------------------------
            # Mandatory fields
            # -----------------------------------------------------

            if not debt_schedule_id:
                row_errors.append({
                    "column": "Debt Schedule ID",
                    "value": debt_schedule_id or "",
                    "error": "Missing Debt Schedule ID",
                })

            if not loan_reference:
                row_errors.append({
                    "column": "Loan Reference Number",
                    "value": loan_reference or "",
                    "error": "Missing Loan Reference Number",
                })

            if not due_date:
                row_errors.append({
                    "column": "Due Date",
                    "value": due_date or "",
                    "error": "Missing Due Date",
                })

            if not expected_date:
                row_errors.append({
                    "column": "Expected Repayment Date",
                    "value": expected_date or "",
                    "error": "Missing Expected Repayment Date",
                })

            if not currency:
                row_errors.append({
                    "column": "Currency",
                    "value": currency or "",
                    "error": "Missing Currency",
                })

            # -----------------------------------------------------
            # Currency
            # -----------------------------------------------------

            currency_rec = False
            lak_values = {}

            if currency:
                currency_rec = Currency.search([("name","=",str(currency).strip(),)],limit=1,)
                if not currency_rec:
                    row_errors.append({
                        "column": "Currency",
                        "value": currency,
                        "error": (f"Currency '{currency}' " "does not exist"),})

                elif not currency_rec.active:
                    row_errors.append({
                        "column": "Currency",
                        "value": currency,
                        "error": (f"Currency '{currency}' ""is inactive"),})

                elif expected_date:
                    try:

                        lak_values = self._prepare_lak_amounts(
                            currency_rec,
                            principal_amount,
                            interest_amount,
                            penalty_amount,
                            expected_date,
                        )

                    except Exception as e:

                        row_errors.append({
                            "column": "Currency / Exchange Rate",
                            "value": currency,
                            "error": str(e),
                        })

            # -----------------------------------------------------
            # Principal Account
            # -----------------------------------------------------

            principal_account = False

            if principal_code:
                principal_account = Account.search([("code","=",str(principal_code).strip(),)],limit=1,)

                if not principal_account:
                    row_errors.append({
                        "column": "Principal Account",
                        "value": principal_code,
                        "error": "Principal Account Not Found",
                    })

            else:
                row_errors.append({
                    "column": "Principal Account",
                    "value": "",
                    "error": "Principal Account is required",
                })

            # -----------------------------------------------------
            # Interest Account
            # -----------------------------------------------------

            interest_account = False

            if interest_code:
                interest_account = Account.search([("code","=",str(interest_code).strip(),)],limit=1,)
                if not interest_account:
                    row_errors.append({
                        "column": "Interest Account",
                        "value": interest_code,
                        "error": "Interest Account Not Found",
                    })
            else:
                row_errors.append({
                    "column": "Interest Account",
                    "value": "",
                    "error": "Interest Account is required",
                })

            # -----------------------------------------------------
            # Penalty Account
            # -----------------------------------------------------

            penalty_account = False

            if penalty_code:
                penalty_account = Account.search([("code","=",str(penalty_code).strip(),)],limit=1,)
                if not penalty_account:
                    row_errors.append({
                        "column": "Penalty Account",
                        "value": penalty_code,
                        "error": "Penalty Account Not Found",
                    })
            else:
                row_errors.append({
                    "column": "Penalty Account",
                    "value": "",
                    "error": "Penalty Account is required",
                })

            # -----------------------------------------------------
            # Budget Validation
            # -----------------------------------------------------

            if not row_errors:

                Budget = self.env["budget.budget"]

                today = fields.Date.today()

                is_future_year = (
                    expected_date.year > today.year
                )

                # ---------------------------------------------------------
                # Find approved budget for the repayment date
                # ---------------------------------------------------------

                budget = Budget.search([
                    ("state", "=", "approved"),
                    ("date_from", "<=", expected_date),
                    ("date_to", ">=", expected_date),
                ], limit=1)

                validations = [
                    (
                        principal_account,
                        lak_values.get("principal_amount_lak", 0.0),
                        "Principal",
                    ),
                    (
                        interest_account,
                        lak_values.get("interest_amount_lak", 0.0),
                        "Interest",
                    ),
                    (
                        penalty_account,
                        lak_values.get("penalty_amount_lak", 0.0),
                        "Penalty",
                    ),
                ]

                # =========================================================
                # CURRENT YEAR
                #
                # Budget MUST exist.
                # Matching budget line MUST exist.
                # Balance MUST be sufficient.
                # =========================================================

                if not is_future_year:

                    # -----------------------------------------------------
                    # Budget is mandatory
                    # -----------------------------------------------------

                    if not budget:

                        row_errors.append({
                            "column": "Budget",
                            "value": expected_date,
                            "error": "No Approved Budget Found",
                        })

                    else:

                        for account, amount, description in validations:

                            # No amount -> nothing to check
                            if not amount or amount <= 0:
                                continue

                            # Account should already have been validated above,
                            # but keep this protection here.
                            if not account:
                                row_errors.append({
                                    "column": f"{description} Account",
                                    "value": "",
                                    "error": (
                                        f"{description} Account is required."
                                    ),
                                })
                                continue

                            # -------------------------------------------------
                            # Find ALL matching debt budget lines
                            # -------------------------------------------------

                            budget_lines = budget.budget_line_ids.filtered(
                                lambda line:
                                    line.segment1
                                    and line.segment1.is_debt
                                    and line.account_id
                                    and line.account_id.id == account.id
                            )

                            # -------------------------------------------------
                            # Current year:
                            # Budget line is mandatory.
                            # -------------------------------------------------

                            if not budget_lines:

                                row_errors.append({
                                    "column": f"{description} Account",
                                    "value": account.code,
                                    "error": (
                                        f"No approved budget line found "
                                        f"for {description} Account "
                                        f"{account.code}."
                                    ),
                                })

                                continue

                            # -------------------------------------------------
                            # Check whether ANY matching line has enough balance
                            # -------------------------------------------------

                            sufficient_lines = budget_lines.filtered(
                                lambda line:
                                    line.balance >= amount
                            )

                            if not sufficient_lines:

                                available_balance = max(
                                    budget_lines.mapped("balance") or [0.0]
                                )

                                row_errors.append({
                                    "column": f"{description} Amount",
                                    "value": amount,
                                    "error": (
                                        f"Insufficient Budget for {description}. "
                                        f"Available: "
                                        f"{available_balance:.2f}, "
                                        f"Required: "
                                        f"{amount:.2f} LAK"
                                    ),
                                })

                # =========================================================
                # FUTURE YEAR
                #
                # Budget is NOT mandatory.
                #
                # Case 1:
                #   No budget
                #       -> ALLOW
                #
                # Case 2:
                #   Budget exists but no matching budget line
                #       -> ALLOW
                #
                # Case 3:
                #   Budget exists and matching line exists
                #   with sufficient balance
                #       -> ALLOW
                #
                # Case 4:
                #   Budget exists and matching line exists
                #   but balance is insufficient
                #       -> REJECT
                # =========================================================

                else:

                    # -----------------------------------------------------
                    # No budget -> future schedule is allowed
                    # -----------------------------------------------------

                    if not budget:
                        pass

                    else:

                        for account, amount, description in validations:

                            if not amount or amount <= 0:
                                continue

                            if not account:
                                row_errors.append({
                                    "column": f"{description} Account",
                                    "value": "",
                                    "error": (
                                        f"{description} Account is required."
                                    ),
                                })
                                continue

                            # -------------------------------------------------
                            # Find matching debt budget lines
                            # -------------------------------------------------

                            budget_lines = budget.budget_line_ids.filtered(
                                lambda line:
                                    line.segment1
                                    and line.segment1.is_debt
                                    and line.account_id
                                    and line.account_id.id == account.id
                            )

                            # -------------------------------------------------
                            # Future year:
                            # No matching line -> ALLOW
                            # -------------------------------------------------

                            if not budget_lines:
                                continue

                            # -------------------------------------------------
                            # Matching line exists.
                            # It MUST have sufficient balance.
                            # -------------------------------------------------

                            sufficient_lines = budget_lines.filtered(
                                lambda line:
                                    line.balance >= amount
                            )

                            if not sufficient_lines:

                                available_balance = max(
                                    budget_lines.mapped("balance") or [0.0]
                                )

                                row_errors.append({
                                    "column": f"{description} Amount",
                                    "value": amount,
                                    "error": (
                                        f"Insufficient Budget for {description}. "
                                        f"Available: "
                                        f"{available_balance:.2f}, "
                                        f"Required: "
                                        f"{amount:.2f} LAK"
                                    ),
                                })
            # =====================================================
            # Store errors for this row
            # =====================================================

            if row_errors:
                for row_error in row_errors:
                    errors.append({
                        "excel_row": row_no,
                        "column": row_error["column"],
                        "value": row_error["value"],
                        "record": (
                            debt_schedule_id
                            or loan_reference
                            or ""
                        ),
                        "error": row_error["error"],
                    })

                continue

            # =====================================================
            # Prepare Values
            #
            # IMPORTANT:
            # Still NOT creating/updating the database.
            # =====================================================

            vals = {
                "loan_reference_number": loan_reference,
                "due_date": due_date,
                "expected_repayment_date": expected_date,
                "currency": currency,
                "currency_id": currency_rec.id,
                "due_principal_amount":principal_amount or 0,
                "due_interest_amount":interest_amount or 0,
                "due_penalty_amount":penalty_amount or 0,
                "principal_account_id":principal_account.id,
                "interest_account_id":interest_account.id,
                "penalty_account_id":penalty_account.id,
                #"timestamp": timestamp,
                "principal_amount_lak":lak_values["principal_amount_lak"],
                "interest_amount_lak":lak_values["interest_amount_lak"],
                "penalty_amount_lak":lak_values["penalty_amount_lak"],
                "exchange_rate":lak_values["exchange_rate"],
                 # Re-imported data starts the workflow again
                "state": "draft",
                "error_message": False,
            }

            validated_rows.append({
                "schedule_id": debt_schedule_id,
                "vals": vals,
            })

        # =========================================================
        # IMPORTANT
        #
        # If even ONE error exists:
        #
        # DO NOT IMPORT ANYTHING.
        # =========================================================

        if errors:
            error_file = self._generate_import_error_report(errors=errors,headers=headers,import_type="schedule",)

            self.write({
                "error_count": len(errors),
                "error_file": error_file,
                "error_file_name": (
                    "Debt_Schedule_Import_Errors.xlsx"
                ),
                "state": "error",
            })

            return {
                "type": "ir.actions.act_window",
                "res_model": "dmfas.upload.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # =========================================================
        # PASS 2
        #
        # ONLY reached when ALL rows are valid.
        # =========================================================

        imported_count = 0

        for item in validated_rows:

            vals = item["vals"]

            schedule = DebtSchedule.search([("debt_service_schedule_id","=",item["schedule_id"],)],limit=1,)

            if schedule:
                schedule.write(vals)
            else:
                vals.update({
                    "debt_service_schedule_id":item["schedule_id"],
                    "state": "draft",
                })

                DebtSchedule.create(vals)

            imported_count += 1

        # =========================================================
        # Success
        # =========================================================

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Import Successful"),
                "message": _(
                    "%s debt schedule record(s) "
                    "imported successfully."
                ) % imported_count,
                "type": "success",
                "sticky": False,
            },
        }


    def _import_lender(self, workbook, sheet):

        Country = self.env["res.country"]
        Lender = self.env["debt.commitment.lender.granter"]

        # =========================================================
        # Original Excel headers
        # =========================================================

        headers = [str(cell.value).strip() if cell.value is not None else '' for cell in sheet[1]]
  
        # =========================================================
        # Validation containers
        # =========================================================

        errors = []
        validated_rows = []

        # =========================================================
        # PASS 1 - VALIDATION ONLY
        # =========================================================

        for row_no, row in enumerate(sheet.iter_rows(min_row=2,values_only=True,),start=2):

            if not any(row):
                continue

            lender_id = row[0]
            legal_name = row[1]
            party_type = row[2]
            relationship_type = row[3]
            country_code = row[4]
            address1 = row[5]
            address2 = row[6]
            city = row[7]
            postal = row[8]
            email = row[9]
            mobile = row[10]
            telephone = row[11]
            fax = row[12]
            website = row[13]
            payment_method = row[14]
            bank_name = row[15]
            bank_country = row[16]
            bank_swift = row[17]
            bank_account = row[18]
            bank_iban = row[19]
            account_currency = row[20]
            intermediary_country = row[21]
            intermediary_bank = row[22]
            intermediary_swift = row[23]
            #timestamp = row[24]
            tin = row[25]

            row_errors = []

            # ---------------------------------------------------------
            # Check existing record
            # ---------------------------------------------------------

            existing_lender = False

            if lender_id:
                existing_lender = Lender.search([("entity_reference_id","=",str(lender_id).strip(),)],limit=1,)

                # Already processed/validated.
                # Do not update and do not report an error.
                if existing_lender and existing_lender.state in ("validated","processed",):
                    continue


            # -----------------------------------------------------
            # Lender ID
            # -----------------------------------------------------

            if not lender_id:
                row_errors.append({
                    "column": "Lender ID",
                    "value": "",
                    "error": "Missing Lender ID",
                })

            # -----------------------------------------------------
            # Legal Name
            # -----------------------------------------------------

            if not legal_name:
                row_errors.append({
                    "column": "Legal Name",
                    "value": "",
                    "error": "Missing Legal Name",
                })

            # -----------------------------------------------------
            # Party Type
            # -----------------------------------------------------

            if party_type not in ("LENDER","GRANTER"):
                row_errors.append({
                    "column": "Party Type",
                    "value": party_type or "",
                    "error": (
                        "Party Type must be "
                        "LENDER or GRANTER"
                    ),
                })

            # -----------------------------------------------------
            # Country
            # -----------------------------------------------------

            country = False

            if country_code:
                country = Country.search([("code","=",str(country_code).strip(),)],limit=1,)
                if not country:
                    row_errors.append({
                        "column": "Country Code",
                        "value": country_code,
                        "error": "Invalid Country Code",
                    })

            # -----------------------------------------------------
            # Email
            # -----------------------------------------------------

            if email:
                email = str(email).strip()
                if "@" not in email:
                    row_errors.append({
                        "column": "Email",
                        "value": email,
                        "error": "Invalid Email",
                    })

            # =====================================================
            # Collect errors
            # =====================================================

            if row_errors:

                for row_error in row_errors:
                    errors.append({
                        "excel_row": row_no,
                        "column": row_error["column"],
                        "value": row_error["value"],
                        "record": lender_id or legal_name or "",
                        "error": row_error["error"],
                    })

                continue

            # =====================================================
            # Prepare values
            #
            # NO database write yet.
            # =====================================================

            vals = {
                "entity_reference_id": lender_id,
                "legal_name": legal_name,
                "partnership_type": party_type,
                "relationship_nature": relationship_type,
                "country_code": country_code,
                "country_id": country.id if country else False,
                "address_line1": address1,
                "address_line2": address2,
                "city": city,
                "postal_code": postal,
                "email": email,
                "mobile_number": mobile,
                "telephone": telephone,
                "fax_number": fax,
                "website": website,
                "payment_method": payment_method,
                "bank_name": bank_name,
                "bank_country": bank_country,
                "bank_swift_code": bank_swift,
                "bank_account_number": bank_account,
                "bank_iban_number": bank_iban,
                "account_currency": account_currency,
                "intermediate_bank_country":intermediary_country,
                "intermediate_bank":intermediary_bank,
                "intermediate_bank_swift_code":intermediary_swift,
                #"timestamp": timestamp,
                "state": "draft",
                "error_message": False,
                "tin": tin
            }

            validated_rows.append({
                "lender_id": lender_id,
                "vals": vals,
            })

        # =========================================================
        # STOP IMPORT IF ANY ERROR EXISTS
        # =========================================================

        if errors:

            error_file = self._generate_import_error_report(errors=errors,headers=headers,import_type="lender",)

            self.write({
                "error_count": len(errors),
                "error_file": error_file,
                "error_file_name":
                    "Lender_Import_Errors.xlsx",
                "state": "error",
            })

            return {
                "type": "ir.actions.act_window",
                "res_model": "dmfas.upload.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # =========================================================
        # PASS 2 - DATABASE IMPORT
        #
        # Only reached when ALL rows are valid.
        # =========================================================

        imported_count = 0

        for item in validated_rows:

            lender = Lender.search([("entity_reference_id","=",item["lender_id"],)],limit=1,)

            vals = item["vals"]

            if lender:
                lender.write(vals)
            else:
                vals["state"] = "draft"
                Lender.create(vals)

            imported_count += 1

        # =========================================================
        # Success
        # =========================================================

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Import Successful"),
                "message": _(
                    "%s lender/granter record(s) "
                    "imported successfully."
                ) % imported_count,
                "type": "success",
                "sticky": False,
            },
        }



    _CSV_DATE_FORMATS = (
        "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S")

    
    def _check_file_format(self):
        """Return (extension, bytes) or raise UserError for unsupported files."""
        self.ensure_one()
        name = (self.file_name or "").strip().lower()
        ext = os.path.splitext(name)[1]

        if ext not in (".xlsx", ".csv"):
            raise UserError(_(
                "Unsupported file format '%s'. "
                "Please upload an Excel (.xlsx) or CSV (.csv) file.") % (ext or name))

        data = base64.b64decode(self.upload_file)
        if not data:
            raise UserError(_("The uploaded file is empty."))
        if len(data) > 10 * 1024 * 1024:
            raise UserError(_("The uploaded file is larger than 10 MB."))
        # a PDF renamed to .xlsx or .csv is still a PDF
        if data[:4] == b"%PDF":
            raise UserError(_(
                "Unsupported file format 'pdf'. "
                "Please upload an Excel (.xlsx) or CSV (.csv) file."))
        return ext, data

    def _csv_value(self, value):
        """CSV gives text only. Convert to date / number like Excel would."""
        value = (value or "").strip()
        if value == "":
            return None
        for fmt in self._CSV_DATE_FORMATS:
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                pass
        # numbers (no leading zeros, so codes like 0123 stay text)
        if re.fullmatch(r"-?(0|[1-9]\d{0,14})(\.\d+)?", value):
            return float(value) if "." in value else int(value)
        return value

    def _csv_to_workbook(self, data):
        try:
            text = data.decode("utf-8-sig")        # handles the Excel BOM
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel

        rows = [[self._csv_value(c) for c in r]
                for r in csv.reader(io.StringIO(text), dialect)]
        if not rows:
            raise UserError(_("The uploaded file is empty."))

        # Excel sheets are rectangular; the importers read columns by position
        width = max(30, max(len(r) for r in rows))
        wb = openpyxl.Workbook()
        ws = wb.active
        for r in rows:
            ws.append(r + [None] * (width - len(r)))
        return wb


