from odoo import api, fields, models, _
import base64
import io
import re

from odoo.exceptions import UserError, ValidationError

class AccountImportWizard(models.TransientModel):
    _name = "account.import.wizard"
    _description = "Import Account Template"

    file = fields.Binary(
        required=True
    )

    filename = fields.Char()

    model_name = fields.Char()

    state = fields.Selection([("upload", "Upload"),("error", "Error"),],default="upload",required=True,)

    error_count = fields.Integer(string="Error Rows",readonly=True,)

    error_file = fields.Binary(string="Error Report",readonly=True,)

    error_file_name = fields.Char(string="Error Report Filename",readonly=True,)

    def _prepare_lak_amounts(self,currency_rec,principal_amount,interest_amount,penalty_amount,repayment_date,):
        """
        Convert imported amounts into LAK using
        res.currency.rate.
        """

        company_currency = self.env.company.currency_id

        # Already LAK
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

    def _generate_import_error_report(self,errors,headers,import_type,):
        """
        Generate a clean Excel validation error report.

        The original uploaded Excel file is NOT modified.

        The report contains only validation errors.
        """

        try:
            import openpyxl

            from openpyxl.styles import (
                Font,
                PatternFill,
                Alignment,
                Border,
                Side,
            )

        except ImportError:

            raise ValidationError(
                _(
                    "openpyxl library is required. "
                    "Install it with: pip install openpyxl"
                )
            )

        # =========================================================
        # Create workbook
        # =========================================================

        wb = openpyxl.Workbook()

        ws = wb.active

        # =========================================================
        # Sheet name
        # =========================================================

        sheet_names = {
            "lender": "Lender Errors",
            "debt_schedule": "Debt Schedule Errors",
            "payment_request": "Payment Request Errors",
            "disbursement": "Disbursement Errors",
            "deposit": "Deposit Errors",
        }

        ws.title = sheet_names.get(import_type,"Import Validation Errors",)

        # =========================================================
        # Title
        # =========================================================

        title_names = {
            "lender":"Lender / Granter Import Validation Errors",

            "debt_schedule":"Debt Schedule Import Validation Errors",

            "payment_request":"Payment Request Import Validation Errors",

            "disbursement":"Disbursement Import Validation Errors",

            "deposit":"Deposit Notification Import Validation Errors",
        }

        title = title_names.get(import_type,"Import Validation Errors",)

        ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=7,)

        title_cell = ws.cell(row=1,column=1,value=title,)

        title_cell.font = Font(bold=True,size=14,color="FFFFFF",)

        title_cell.fill = PatternFill(start_color="C00000",end_color="C00000",fill_type="solid",)

        title_cell.alignment = Alignment(horizontal="center",vertical="center",)

        ws.row_dimensions[1].height = 30

        # =========================================================
        # Summary
        # =========================================================

        ws.cell(row=3,column=1,value="Total Error Rows:",).font = Font(bold=True,size=11,)

        error_rows = len(set(error.get("excel_row") for error in errors))

        error_count_cell = ws.cell(row=3,column=2,value=error_rows,)

        error_count_cell.font = Font(bold=True,size=11,color="C00000",)

        # =========================================================
        # Report headers
        # =========================================================

        report_headers = [
            "#",
            "Excel Row",
            "Column",
            "Invalid Value",
            "Record",
            "Error",
            "Import Type",
        ]

        header_fill = PatternFill(start_color="4472C4",end_color="4472C4",fill_type="solid",)

        header_font = Font(bold=True,size=11,color="FFFFFF",)

        thin_border = Border(
            left=Side(
                style="thin",
                color="D0D0D0",),
            right=Side(
                style="thin",
                color="D0D0D0",),
            top=Side(
                style="thin",
                color="D0D0D0",),
            bottom=Side(
                style="thin",
                color="D0D0D0",),
        )

        for column_index, header in enumerate(report_headers,start=1,):

            cell = ws.cell(row=5,column=column_index,value=header,)

            cell.font = header_font

            cell.fill = header_fill

            cell.alignment = Alignment(horizontal="center",vertical="center",)

            cell.border = thin_border

        # =========================================================
        # Error rows
        # =========================================================

        error_fill = PatternFill(
            start_color="FFF2CC",
            end_color="FFF2CC",
            fill_type="solid",
        )

        alternate_fill = PatternFill(
            start_color="F2F2F2",
            end_color="F2F2F2",
            fill_type="solid",
        )

        for index, error in enumerate(
            errors,
            start=1,
        ):

            excel_row = 5 + index

            values = [
                index,
                error.get("excel_row", ""),
                error.get("column", ""),
                error.get("value", ""),
                error.get("record", ""),
                error.get("error", ""),
                import_type,
            ]

            for column_index, value in enumerate(values,start=1,):

                cell = ws.cell(
                    row=excel_row,
                    column=column_index,
                    value=value,
                )

                cell.border = thin_border

                cell.alignment = Alignment(
                    vertical="top",
                    wrap_text=True,
                )

            # Highlight invalid value

            ws.cell(
                row=excel_row,
                column=4,
            ).fill = error_fill

            # Alternate row

            if index % 2 == 0:

                for column_index in range(1, 8):

                    if column_index == 4:
                        continue

                    ws.cell(
                        row=excel_row,
                        column=column_index,
                    ).fill = alternate_fill

        # =========================================================
        # Formatting
        # =========================================================

        ws.column_dimensions["A"].width = 8
        ws.column_dimensions["B"].width = 12
        ws.column_dimensions["C"].width = 30
        ws.column_dimensions["D"].width = 25
        ws.column_dimensions["E"].width = 30
        ws.column_dimensions["F"].width = 60
        ws.column_dimensions["G"].width = 25

        ws.freeze_panes = "A6"

        if errors:

            ws.auto_filter.ref = (
                f"A5:G{5 + len(errors)}"
            )

        # =========================================================
        # Generate binary
        # =========================================================

        output = io.BytesIO()

        wb.save(output)

        output.seek(0)

        return base64.b64encode(output.getvalue())
    

    def action_back_to_upload(self):

        self.write({
            "state": "upload",
            "error_count": 0,
            "error_file": False,
            "error_file_name": False,
            "file": False,
            "filename": False,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "account.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }
    
    def action_download_error_report(self):

        if not self.error_file:
            raise UserError(
                _("No error report is available.")
            )

        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content/%s?download=true"
                % self.id
            ),
            "target": "self",
        }

    def action_import(self):

        if self.model_name == "debt.commitment.lender.granter":
            return self._import_lenders()

        elif self.model_name == "debt.commitment.schedule":
            return self._import_debt_schedule()

        elif self.model_name == "debt.commitment.payment.request":
            return self._import_payment_request()

        elif self.model_name == "debt.commitment.disbursement.schedule":
            return self._import_disbursement_schedule()
        
        elif self.model_name == "debt.commitment.deposit.notification":
            return self._import_deposit_notification()

        return True

    def _import_lenders(self):

        # =========================================================
        # Load openpyxl
        # =========================================================

        try:
            import openpyxl

        except ImportError:

            raise ValidationError(
                _(
                    "openpyxl library is required. "
                    "Install it with: pip install openpyxl"
                )
            )

        # =========================================================
        # Load workbook
        # =========================================================

        workbook = openpyxl.load_workbook(filename=io.BytesIO(base64.b64decode(self.file)))

        sheet = workbook.active

        Country = self.env["res.country"]

        Lender = self.env["debt.commitment.lender.granter"]

        # =========================================================
        # Read original headers
        # =========================================================

        headers = [str(cell.value).strip() if cell.value is not None else "" for cell in sheet[1]]

        # =========================================================
        # Containers
        # =========================================================

        errors = []

        validated_rows = []

        # =========================================================
        # PASS 1
        #
        # Validation only.
        #
        # NO database writes.
        # =========================================================

        for row_no, row in enumerate(sheet.iter_rows(min_row=2,values_only=True,),start=2,):

            # -----------------------------------------------------
            # Ignore completely blank rows
            # -----------------------------------------------------

            if not any(row):
                continue

            # -----------------------------------------------------
            # Read columns
            # -----------------------------------------------------

            lender_id = row[0]
            legal_name = row[1]
            party_type = row[2]
            relationship = row[3]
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
            inter_country = row[21]
            inter_bank = row[22]
            inter_swift = row[23]
            timestamp = row[24]

            row_errors = []

            # =====================================================
            # Lender ID
            # =====================================================

            if not lender_id:

                row_errors.append({
                    "column": "Lender ID",
                    "value": "",
                    "error": "Missing Lender ID",
                })

            # =====================================================
            # Legal Name
            # =====================================================

            if not legal_name:

                row_errors.append({
                    "column": "Legal Name",
                    "value": "",
                    "error": "Missing Legal Name",
                })

            # =====================================================
            # Party Type
            # =====================================================

            if party_type not in (
                "LENDER",
                "GRANTER",
            ):

                row_errors.append({
                    "column": "Party Type",
                    "value": party_type or "",
                    "error": (
                        "Party Type must be "
                        "LENDER or GRANTER"
                    ),
                })

            # =====================================================
            # Relationship
            # =====================================================

            if relationship not in (
                "local",
                "Bilateral",
                "Multilateral",
            ):

                row_errors.append({
                    "column": "Relationship Type",
                    "value": relationship or "",
                    "error": (
                        "Relationship Type must be "
                        "local, Bilateral or Multilateral"
                    ),
                })

            # =====================================================
            # Country
            # =====================================================

            country = False

            if country_code:

                country = Country.search([("code","=",str(country_code).strip(),)],limit=1,)

                if not country:

                    row_errors.append({
                        "column": "Country Code",
                        "value": country_code,
                        "error": "Invalid Country Code",
                    })

            # =====================================================
            # Email
            # =====================================================

            if email:

                email = str(email).strip()

                if not re.match(
                    r"^[^@]+@[^@]+\.[^@]+$",
                    email,
                ):

                    row_errors.append({
                        "column": "Email",
                        "value": email,
                        "error": "Invalid Email",
                    })

            # =====================================================
            # Payment Method
            # =====================================================

            if payment_method:

                if payment_method not in (
                    "SWIFT",
                    "BANK_TRANSFER",
                ):

                    row_errors.append({
                        "column": "Payment Method",
                        "value": payment_method,
                        "error": (
                            "Payment Method must be "
                            "SWIFT or BANK_TRANSFER"
                        ),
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
                        "record": (
                            lender_id
                            or legal_name
                            or ""
                        ),
                        "error": row_error["error"],
                    })

                continue

            # =====================================================
            # Prepare database values
            #
            # NO DATABASE WRITE HERE.
            # =====================================================

            vals = {

                "entity_reference_id": lender_id,

                "legal_name": legal_name,

                "partnership_type": party_type,

                "relationship_nature": relationship,

                "country_code": country_code,

                "country_id":
                    country.id
                    if country
                    else False,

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

                "bank_account_number":
                    bank_account,

                "bank_iban_number":
                    bank_iban,

                "account_currency":
                    account_currency,

                "intermediate_bank_country":
                    inter_country,

                "intermediate_bank":
                    inter_bank,

                "intermediate_bank_swift_code":
                    inter_swift,

                "timestamp": timestamp,
            }

            validated_rows.append({
                "lender_id": lender_id,
                "vals": vals,
            })

        # =========================================================
        # STOP IF ANY ERROR
        # =========================================================

        if errors:

            error_file = (
                self._generate_import_error_report(
                    errors=errors,
                    headers=headers,
                    import_type="lender",
                )
            )

            error_row_count = len(
                set(
                    error["excel_row"]
                    for error in errors
                )
            )

            self.write({
                "error_count": error_row_count,

                "error_file": error_file,

                "error_file_name":
                    "Lender_Import_Errors.xlsx",

                "state": "error",
            })

            return {
                "type": "ir.actions.act_window",
                "res_model": "account.import.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # =========================================================
        # PASS 2
        #
        # ALL rows are valid.
        #
        # NOW we touch the database.
        # =========================================================

        imported_count = 0

        for item in validated_rows:

            lender = Lender.search(
                [
                    (
                        "entity_reference_id",
                        "=",
                        item["lender_id"],
                    )
                ],
                limit=1,
            )

            vals = item["vals"]

            # -----------------------------------------------------
            # Existing record
            # -----------------------------------------------------

            if lender:

                lender.write(vals)

            # -----------------------------------------------------
            # New record
            # -----------------------------------------------------

            else:

                vals["state"] = "draft"

                Lender.create(vals)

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
                    "%s lender/granter record(s) "
                    "imported successfully."
                ) % imported_count,
                "type": "success",
                "sticky": False,
            },
        }

    def _import_debt_schedule(self):
        """
        Import data for Debt Schedule Staging.
        """
        try:
            import openpyxl
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        workbook = openpyxl.load_workbook(
            filename=io.BytesIO(base64.b64decode(self.file))
        )

        sheet = workbook.active

        Account = self.env["account.account"]
        DebtSchedule = self.env["debt.commitment.schedule"]

        errors = []

        # Skip header
        for row_no, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):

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
            timestamp = row[11]

            error_message = ""

            if not debt_schedule_id:
                error_message += "Missing Debt Schedule ID | "

            if not loan_reference:
                error_message += "Missing Loan Reference | "

            if not currency:
                error_message += "Missing Currency | "
            
            currency_rec = self.env["res.currency"].search([("name", "=", currency)],limit=1)

            if not currency_rec:
                error_message += "Invalid Currency | "
            
            lak_values = {}

            if currency_rec:
                lak_values = self._prepare_lak_amounts(
                    currency_rec,
                    principal_amount,
                    interest_amount,
                    penalty_amount,
                    expected_date,
                )
            
            principal_account = False

            if principal_code:

                principal_account = Account.search([("code", "=", str(principal_code).strip())],limit=1)
                if not principal_account:
                    error_message += "Principal Account Not Found | "
            else:
                error_message += "Principal Account Not Found | "
            
            interest_account = False

            if interest_code:
                interest_account = Account.search([("code", "=", str(interest_code).strip())],limit=1)
                if not interest_account:
                    error_message += "Interest Account Not Found | "
            else:
                error_message += "Interest Account Not Found | "
            
            penalty_account = False

            if penalty_code:
                penalty_account = Account.search([("code", "=", str(penalty_code).strip())],limit=1)

                if not penalty_account:
                    error_message += "Penalty Account Not Found | "
            else:
                error_message += "Penalty Account Not Found | "
            
            # ---------------------------------------------------
            # Budget Validation
            # ---------------------------------------------------

            if not error_message:

                Budget = self.env["budget.budget"]

                budget = Budget.search([
                    ("state", "=", "approved"),
                    ("date_from", "<=", expected_date),
                    ("date_to", ">=", expected_date),
                ], limit=1)

                if not budget:

                    error_message += "No Approved Budget Found | "

                else:

                    budget_checks = [

                        (
                            principal_account,
                            lak_values["principal_amount_lak"],
                            "Principal",
                        ),

                        (
                            interest_account,
                            lak_values["interest_amount_lak"],
                            "Interest",
                        ),

                        (
                            penalty_account,
                            lak_values["penalty_amount_lak"],
                            "Penalty",
                        ),

                    ]

                    for account, amount, description in budget_checks:

                        if not amount or amount <= 0:
                            continue

                        budget_line = budget.budget_line_ids.filtered(
                            lambda line:
                                line.segment1
                                and line.segment1.is_debt
                                and line.account_id
                                and line.account_id.id == account.id
                        )

                        if not budget_line:
                            error_message += (
                                f"No Approved Budget Found for "
                                f"{description} Account | ")
                            continue

                        budget_line = budget_line[0]

                        if budget_line.balance < amount:
                            error_message += (
                                f"Insufficient Budget for "
                                f"{description}. "
                                f"Available : {budget_line.balance} "
                                f"Required : {amount} | "
                            )

            # ---------------------------------------------------
            # Validation Failed
            # ---------------------------------------------------

            if error_message:
                sheet.cell(row=row_no,column=13,).value = error_message.rstrip(" | ")
                continue

            schedule = DebtSchedule.search([("debt_service_schedule_id", "=", debt_schedule_id)], limit=1)

            vals = {
                "loan_reference_number": loan_reference,
                "due_date": due_date,
                "expected_repayment_date": expected_date,
                "currency": currency,
                "currency_id": currency_rec.id if currency_rec else False,
                "due_principal_amount": principal_amount or 0,
                "due_interest_amount": interest_amount or 0,
                "due_penalty_amount": penalty_amount or 0,
                "principal_account_id": principal_account.id if principal_account else False,
                "interest_account_id": interest_account.id if interest_account else False,
                "penalty_account_id": penalty_account.id if penalty_account else False,
                "timestamp": timestamp,
                "principal_amount_lak": lak_values["principal_amount_lak"],
                "interest_amount_lak": lak_values["interest_amount_lak"],
                "penalty_amount_lak": lak_values["penalty_amount_lak"],
                "exchange_rate": lak_values["exchange_rate"],
            }

            if schedule:
                schedule.write(vals)

            else:
                vals["debt_service_schedule_id"] = debt_schedule_id
                vals["state"] = "draft"

                DebtSchedule.create(vals)

            sheet.cell(row=row_no, column=13).value = "Success"

        # ----------------------------------------------------------
        # Save the updated workbook with Import Status column
        # ----------------------------------------------------------

        output = io.BytesIO()
        workbook.save(output)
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


    def _import_payment_request(self):

        try:
            import openpyxl
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        workbook = openpyxl.load_workbook(
            filename=io.BytesIO(base64.b64decode(self.file))
        )

        sheet = workbook.active

        PaymentRequest = self.env["debt.commitment.payment.request"]
        Account = self.env["account.account"]

        for row_no, row in enumerate(
            sheet.iter_rows(min_row=2, values_only=True),
            start=2
        ):

            schedule_id = row[0]
            contract_id = row[1]
            due_date = row[2]
            creditor_name = row[3]
            creditor_country = row[4]
            creditor_address = row[5]
            bank_name = row[6]
            bank_branch = row[7]
            swift = row[8]
            account_no = row[9]
            iban = row[10]
            currency = row[11]
            principal_amount = row[12]
            interest_amount = row[13]
            penalty_amount = row[14]
            total_amount = row[15]
            principal_code = row[16]
            interest_code = row[17]
            penalty_code = row[18]
            timestamp = row[19]

            error_message = ""

            if not schedule_id:
                error_message += "Missing Schedule ID | "

            if not contract_id:
                error_message += "Missing Contract ID | "

            if not creditor_name:
                error_message += "Missing Creditor Name | "

            if not currency:
                error_message += "Missing Currency | "

            Currency = self.env["res.currency"]
            if currency:
                currency_rec = Currency.search([("name", "=", str(currency).strip())],limit=1,)

                if not currency_rec:
                    error_message += "Invalid Currency:Not Found | "
                else:
                    lak_values = self._prepare_lak_amounts(
                        currency_rec,
                        principal_amount,
                        interest_amount,
                        penalty_amount,
                        due_date,
                    )

            principal_account = False

            if principal_code:
                principal_account = Account.search([("code", "=", str(principal_code).strip())],limit=1)

                if not principal_account:
                    error_message += "Principal Account Not Found | "
            else:
                error_message += "Principal Account Not Found | "

            interest_account = False

            if interest_code:
                interest_account = Account.search([("code", "=", str(interest_code).strip())],limit=1)
                if not interest_account:
                    error_message += "Interest Account Not Found | "
            else:
                error_message += "Interest Account Not Found | "

            penalty_account = False

            if penalty_code:
                penalty_account = Account.search([("code", "=", str(penalty_code).strip())],limit=1)

                if not penalty_account:
                    error_message += "Penalty Account Not Found | "
            else:
                error_message += "Penalty Account Not Found | "

            if error_message:
                sheet.cell(row=row_no, column=21).value = error_message
                continue

            payment_request = PaymentRequest.search([("debt_service_schedule_id", "=", schedule_id)],limit=1)

            vals = {
                "loan_reference_number": contract_id,
                "due_date": due_date,
                "lender_name": creditor_name,
                "lender_country": creditor_country,
                "lender_address": creditor_address,
                "lender_bank_name": bank_name,
                "lender_bank_branch": bank_branch,
                "lender_bank_swift_code": swift,
                "lender_bank_account_number": account_no,
                "lender_bank_iban_number": iban,
                "currency": currency,
                "currency_id": currency_rec.id if currency_rec else False,
                "principal_amount": principal_amount or 0,
                "interest_amount": interest_amount or 0,
                "penalty_amount": penalty_amount or 0,
                "total_amount": total_amount or 0,
                "principal_account_id": principal_account.id if principal_account else False,
                "interest_account_id": interest_account.id if interest_account else False,
                "penalty_account_id": penalty_account.id if penalty_account else False,
                "timestamp": timestamp,
                "principal_amount_lak": lak_values["principal_amount_lak"],
                "interest_amount_lak": lak_values["interest_amount_lak"],
                "penalty_amount_lak": lak_values["penalty_amount_lak"],
                "exchange_rate": lak_values["exchange_rate"],
            }

            if payment_request:
                payment_request.write(vals)
            else:
                vals["debt_service_schedule_id"] = schedule_id
                vals["state"] = "draft"
                PaymentRequest.create(vals)

            sheet.cell(row=row_no, column=21).value = "Success"

        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Payment_Request_Import_Result.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }


    def _import_disbursement_schedule(self):

        try:
            import openpyxl
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        workbook = openpyxl.load_workbook(
            filename=io.BytesIO(base64.b64decode(self.file))
        )

        sheet = workbook.active

        Disbursement = self.env["debt.commitment.disbursement.schedule"]
        Account = self.env["account.account"]

        for row_no, row in enumerate(
            sheet.iter_rows(min_row=2, values_only=True),
            start=2
        ):

            source_type = row[0]
            source_ref = row[1]
            disbursement_id = row[2]
            disbursement_seq = row[3]
            disbursement_year = row[4]
            disbursement_month = row[5]
            currency = row[6]
            amount = row[7]
            account_code = row[8]
            timestamp = row[9]

            error_message = ""

            if not disbursement_id:
                error_message += "Missing Disbursement ID | "

            if not source_type:
                error_message += "Missing Source Type | "

            if not source_ref:
                error_message += "Missing Source Reference | "

            if not currency:
                error_message += "Missing Currency | "

            currency_rec = self.env["res.currency"].search(
                [("name", "=", currency)],
                limit=1
            )

            if not currency_rec:
                error_message += "Invalid Currency | "

            account = False

            if account_code:
                account = Account.search(
                    [("code", "=", str(account_code).strip())],
                    limit=1
                )

                if not account:
                    error_message += "Account Not Found | "

            if error_message:
                sheet.cell(row=row_no, column=11).value = error_message
                continue

            disbursement = Disbursement.search(
                [("disbursement_ref_number", "=", disbursement_id)],
                limit=1
            )

            vals = {
                "disbursement_source": source_type,
                "source_reference_number": source_ref,
                "disbursement_sequence": disbursement_seq,
                "disbursement_year": str(disbursement_year) if disbursement_year else False,
                "disbursement_month": disbursement_month,
                "disbursement_currency": currency,
                "currency_id": currency_rec.id if currency_rec else False,
                "disbursement_amount": amount or 0,
                "account_id": account.id if account else False,
                "time_stamp": timestamp,
            }

            if disbursement:
                disbursement.write(vals)
            else:
                vals["disbursement_ref_number"] = disbursement_id
                vals["state"] = "draft"
                Disbursement.create(vals)

            sheet.cell(row=row_no, column=11).value = "Success"

        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Disbursement_Import_Result.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }
    

    def _import_deposit_notification(self):

        try:
            import openpyxl
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        workbook = openpyxl.load_workbook(
            filename=io.BytesIO(base64.b64decode(self.file))
        )

        sheet = workbook.active

        Deposit = self.env["debt.commitment.deposit.notification"]
        Currency = self.env["res.currency"]
        Disbursement = self.env["debt.commitment.disbursement.schedule"]

        for row_no, row in enumerate(
            sheet.iter_rows(min_row=2, values_only=True),
            start=2
        ):

            source_type = row[0]
            source_ref = row[1]
            disbursement_id = row[2]
            disbursement_seq = row[3]
            deposit_bank_account = row[4]
            bank_deposit_ref = row[5]
            deposit_date = row[6]
            deposit_currency = row[7]
            deposit_amount = row[8]
            timestamp = row[9]

            error_message = ""

            if not disbursement_id:
                error_message += "Missing Disbursement ID | "

            if not source_type:
                error_message += "Missing Source Type | "

            if not source_ref:
                error_message += "Missing Source Reference | "

            if not deposit_currency:
                error_message += "Missing Currency | "

            currency_rec = Currency.search(
                [("name", "=", deposit_currency)],
                limit=1
            )

            if not currency_rec:
                error_message += "Invalid Currency | "
            
            disbursement = Disbursement.search(
                [("disbursement_ref_number", "=", disbursement_id)],
                limit=1
            )

            #if not disbursement:
            #    error_message += "Disbursement Schedule Not Found | "

            if error_message:
                sheet.cell(row=row_no, column=11).value = error_message
                continue

            deposit = Deposit.search(
                [("disbursement_ref_number", "=", disbursement_id)],
                limit=1
            )

            vals = {
                "disbursement_source": source_type,
                "source_reference_number": source_ref,
                "disbursement_seq": disbursement_seq,
                "deposit_bank_account": deposit_bank_account,
                "bank_deposit_reference": bank_deposit_ref,
                "deposit_date": deposit_date,
                "deposit_currency": deposit_currency,
                "currency_id": currency_rec.id,
                "deposit_amount": deposit_amount or 0,
                "timestamp": timestamp,
                "disbursement_schedule_id": disbursement.id if disbursement else False,
            }

            if deposit:
                deposit.write(vals)
            else:
                vals["disbursement_ref_number"] = disbursement_id
                vals["state"] = "draft"
                Deposit.create(vals)

            sheet.cell(row=row_no, column=11).value = "Success"

        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Deposit_Notification_Import_Result.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }