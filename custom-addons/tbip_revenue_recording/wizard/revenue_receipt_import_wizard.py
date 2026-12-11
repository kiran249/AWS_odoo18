from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
import base64
from io import BytesIO
import openpyxl
import xlsxwriter

from odoo.fields import Command


class RevenueReceiptImportWizard(models.TransientModel):
    _name = "revenue.receipt.import.wizard"
    _description = "Revenue Receipt Import Wizard"

    file = fields.Binary(
        string="Excel File",
       
    )

    filename = fields.Char()

    source_type = fields.Selection(
    [
        ("tax_system", "TaxRIS / ASYCUDA"),
        ("bank", "Bank / Online Collection"),
    ],
    string="Source Type",
    default="tax_system",
)


 

    # def action_download_template(self):
    #     self.ensure_one()

    #     output = BytesIO()

    #     workbook = xlsxwriter.Workbook(
    #         output,
    #         {"in_memory": True}
    #     )

    #     if self.source_type == "tax_system":
    #         sheet_name = "TaxRIS Template"
    #         file_name = "TaxRIS_Revenue_Receipt_Template.xlsx"
    #         source_label = "TaxRIS / ASYCUDA"
    #     else:
    #         sheet_name = "Bank Online Collection Template"
    #         file_name = "Bank_Online_Revenue_Receipt_Template.xlsx"
    #         source_label = "Bank / Online Collection"

    #     worksheet = workbook.add_worksheet(sheet_name)

    #     # -------------------------------------------------------
    #     # Hidden sheet for Payment Mode dropdown
    #     # -------------------------------------------------------
    #     payment_sheet = workbook.add_worksheet("Payment Modes")

    #     payment_categories = [
    #         "Cash",
    #         "Cheque",
    #         "EFT",
    #         "Card",
    #         "RTGS",
    #         "NEFT",
    #         "Other",
    #     ]

    #     for row, category in enumerate(payment_categories):
    #         payment_sheet.write(row, 0, category)

    #     payment_sheet.hide()

    #     title_format = workbook.add_format({
    #         "bold": True,
    #         "font_size": 12,
    #     })

    #     header_format = workbook.add_format({
    #         "bold": True,
    #         "bg_color": "#D9EAD3",
    #         "border": 1,
    #     })

    #     date_format = workbook.add_format({
    #         "num_format": "yyyy-mm-dd",
    #         "border": 1,
    #     })

    #     text_format = workbook.add_format({
    #         "border": 1,
    #     })

    #     amount_format = workbook.add_format({
    #         "num_format": "#,##0.00",
    #         "border": 1,
    #     })

    #     worksheet.write(
    #         0,
    #         0,
    #         "Source Type",
    #         title_format,
    #     )

    #     worksheet.write(
    #         0,
    #         1,
    #         source_label,
    #         text_format,
    #     )

    #     headers = [
    #         "Receipt Date",
    #         "Payer",
    #         "TIN",
    #         "Organization",
    #         "Revenue Account",          
    #         "Payment Mode",
    #         "Journal",
    #         "Amount",
    #         "Description",
    #     ]

    #     for col, header in enumerate(headers):
    #         worksheet.write(
    #             2,
    #             col,
    #             header,
    #             header_format,
    #         )

    #     worksheet.write_datetime(
    #         3,
    #         0,
    #         fields.Date.today(),
    #         date_format,
    #     )

    #     worksheet.write(
    #         3,
    #         1,
    #         "Amed Diallo",
    #         text_format,
    #     )

    #     worksheet.write(
    #         3,
    #         2,
    #         "",
    #         text_format,
    #     )

    #     worksheet.write(
    #         3,
    #         3,
    #         "1000000090000000",
    #         text_format,
    #     )

    #     worksheet.write(
    #         3,
    #         4,
    #         "81110101",
    #         text_format,
    #     )

    #     worksheet.write(
    #         3,
    #         5,
    #         "Bank",
    #         text_format,
    #     )

    #     worksheet.write(
    #         3,
    #         6,
    #         "Bank",
    #         text_format,
    #     )

    #     worksheet.write_number(
    #         3,
    #         7,
    #         5000.00,
    #         amount_format,
    #     )

    #     worksheet.write(
    #         3,
    #         8,
    #         f"Sample {source_label} Import",
    #         text_format,
    #     )

    #     # -------------------------------------------------------
    #     # Payment Mode Dropdown (Column G)
    #     # -------------------------------------------------------
    #     worksheet.data_validation(
    #         3,      # Row 4 (0-based)
    #         5,      # Column G
    #         1000,   # Up to row 1001
    #         5,
    #         {
    #             "validate": "list",
    #             "source": f"='Payment Modes'!$A$1:$A${len(payment_categories)}",
    #             "show_error": False,
    #         },
    #     )

    #     worksheet.set_column("A:A", 18)
    #     worksheet.set_column("B:B", 30)
    #     worksheet.set_column("C:C", 20)
    #     worksheet.set_column("D:D", 25)
    #     worksheet.set_column("E:E", 20)
    #     worksheet.set_column("F:F", 25)
    #     worksheet.set_column("G:G", 25)
    #     worksheet.set_column("H:H", 15)
    #     worksheet.set_column("I:I", 35)

    #     workbook.close()

    #     output.seek(0)

    #     attachment = self.env["ir.attachment"].create({
    #         "name": file_name,
    #         "type": "binary",
    #         "datas": base64.b64encode(output.read()),
    #         "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    #     })

    #     return {
    #         "type": "ir.actions.act_url",
    #         "url": f"/web/content/{attachment.id}?download=true",
    #         "target": "self",
    #     }

    def action_download_template(self):
        self.ensure_one()

        output = BytesIO()

        workbook = xlsxwriter.Workbook(
            output,
            {
                "in_memory": True
            }
        )

        if self.source_type == "tax_system":
            sheet_name = "TaxRIS Template"
            file_name = "TaxRIS_Revenue_Receipt_Template.xlsx"
            source_label = "TaxRIS / ASYCUDA"
        else:
            sheet_name = "Bank Online Collection Template"
            file_name = "Bank_Online_Revenue_Receipt_Template.xlsx"
            source_label = "Bank / Online Collection"


        worksheet = workbook.add_worksheet(sheet_name)


        # -------------------------------------------------------
        # Hidden sheet for Payment Mode dropdown
        # -------------------------------------------------------

        payment_sheet = workbook.add_worksheet("Payment Modes")

        payment_categories = [
            "Cash",
            "Cheque",
            "EFT",
            "Card",
            "RTGS",
            "NEFT",
            "Other",
        ]

        for row, category in enumerate(payment_categories):
            payment_sheet.write(
                row,
                0,
                category
            )

        payment_sheet.hide()


        # -------------------------------------------------------
        # Formats
        # -------------------------------------------------------

        title_format = workbook.add_format(
            {
                "bold": True,
                "font_size": 12,
            }
        )


        header_format = workbook.add_format(
            {
                "bold": True,
                "bg_color": "#D9EAD3",
                "border": 1,
            }
        )


        date_format = workbook.add_format(
            {
                "num_format": "yyyy-mm-dd",
                "border": 1,
            }
        )


        text_format = workbook.add_format(
            {
                "border": 1,
            }
        )


        amount_format = workbook.add_format(
            {
                "num_format": "#,##0.00",
                "border": 1,
            }
        )


        # -------------------------------------------------------
        # Source Information
        # -------------------------------------------------------

        worksheet.write(
            0,
            0,
            "Source Type",
            title_format,
        )

        worksheet.write(
            0,
            1,
            source_label,
            text_format,
        )


        # -------------------------------------------------------
        # Headers
        # -------------------------------------------------------

        
        headers = [
            "Receipt Date", "Payer", "TIN", "Organization", "Revenue Account",
            "Payment Mode", "Journal", "Cheque Number", "External Ref No",
            "Amount", "Description",
            "Receipt Ref",          # NEW
        ]


        for col, header in enumerate(headers):

            worksheet.write(
                2,
                col,
                header,
                header_format,
            )


        # -------------------------------------------------------
        # Sample Data
        # -------------------------------------------------------

        worksheet.write_datetime(
            3,
            0,
            fields.Date.today(),
            date_format,
        )


        worksheet.write(
            3,
            1,
            "Amed Diallo",
            text_format,
        )


        worksheet.write(
            3,
            2,
            "",
            text_format,
        )


        worksheet.write(
            3,
            3,
            "1000000090000000",
            text_format,
        )


        worksheet.write(
            3,
            4,
            "81110101",
            text_format,
        )


        # Payment Mode
        worksheet.write(
            3,
            5,
            "Cash",
            text_format,
        )


        # Journal
        worksheet.write(
            3,
            6,
            "Bank",
            text_format,
        )


        # Cheque Number
        worksheet.write(
            3,
            7,
            "",
            text_format,
        )


        # External Reference
        worksheet.write(
            3,
            8,
            "",
            text_format,
        )


        # Amount
        worksheet.write_number(
            3,
            9,
            5000.00,
            amount_format,
        )


        # Description
        worksheet.write(3,10,f"Sample {source_label} Import",text_format,)

        worksheet.write(3, 11, "R1", text_format)    # sample Receipt Ref


        # -------------------------------------------------------
        # Payment Mode Dropdown
        # Column F (index 5)
        # -------------------------------------------------------

        worksheet.data_validation(
            3,
            5,
            1000,
            5,
            {
                "validate": "list",
                "source": (
                    f"='Payment Modes'!"
                    f"$A$1:$A${len(payment_categories)}"
                ),
                "show_error": False,
            },
        )


        # -------------------------------------------------------
        # Column Widths
        # -------------------------------------------------------

        worksheet.set_column("A:A", 18)
        worksheet.set_column("B:B", 30)
        worksheet.set_column("C:C", 20)
        worksheet.set_column("D:D", 25)
        worksheet.set_column("E:E", 20)
        worksheet.set_column("F:F", 20)
        worksheet.set_column("G:G", 20)
        worksheet.set_column("H:H", 20)
        worksheet.set_column("I:I", 25)
        worksheet.set_column("J:J", 15)
        worksheet.set_column("K:K", 35)
        worksheet.set_column("L:L", 15)


        workbook.close()

        output.seek(0)


        attachment = self.env["ir.attachment"].create(
            {
                "name": file_name,
                "type": "binary",
                "datas": base64.b64encode(
                    output.read()
                ),
                "mimetype":
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }
        )


        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    # def action_import(self):
    #     self.ensure_one()

    #     if not self.file:
    #         raise ValidationError(_("Please upload an Excel file."))

    #     workbook = openpyxl.load_workbook(
    #         BytesIO(base64.b64decode(self.file)),
    #         data_only=True
    #     )

    #     sheet = workbook.active

    #     expected_headers = [
    #         "Receipt Date",
    #         "Payer",
    #         "TIN",
    #         "Organization",
    #         "Revenue Account",
    #         "Payment Mode",
    #         "Journal",          
    #         "Amount",
    #         "Description",
    #     ]

    #     headers = [
    #         (cell.value or "").strip()
    #         for cell in sheet[3]
    #     ]

    #     if headers != expected_headers:
    #         raise ValidationError(
    #             _("Invalid template.\nExpected columns:\n%s")
    #             % ", ".join(expected_headers)
    #         )

    #     RevenueReceipt = self.env["revenue.receipt"]

    #     values_list = []
    #     errors = []

    #     for row_no, row in enumerate(
    #         sheet.iter_rows(
    #             min_row=4,
    #             values_only=True
    #         ),
    #         start=4
    #     ):

    #         if not any(row):
    #             continue

    #         (
    #             receipt_date,
    #             payer,
    #             tin,
    #             organization,
    #             revenue_account,
    #             payment_mode,
    #             journal,               
    #             amount,
    #             description,
    #         ) = row

    #         if not receipt_date:
    #             errors.append(f"Row {row_no}: Receipt Date required.")
    #             continue

    #         if not payer:
    #             errors.append(f"Row {row_no}: Payer required.")
    #             continue

    #         if not organization:
    #             errors.append(f"Row {row_no}: Organization required.")
    #             continue

    #         if not revenue_account:
    #             errors.append(f"Row {row_no}: Revenue Account required.")
    #             continue

    #         if not journal:
    #             errors.append(f"Row {row_no}: Journal required.")
    #             continue

    #         if not payment_mode:
    #             errors.append(f"Row {row_no}: Payment Mode required.")
    #             continue

    #         if amount is None or amount <= 0:
    #             errors.append(
    #                 f"Row {row_no}: Amount must be greater than zero."
    #             )
    #             continue

    #         partner = self.env["res.partner"].search([
    #             ("name", "=", payer)
    #         ], limit=1)

    #         if not partner:
    #             errors.append(
    #                 f"Row {row_no}: Payer '{payer}' not found."
    #             )
    #             continue

    #         segment1 = self.env["account.analytic.account"].search([
    #             ("code", "=", str(organization))
    #         ], limit=1)

    #         if not segment1:
    #             errors.append(
    #                 f"Row {row_no}: Organization '{organization}' not found."
    #             )
    #             continue

    #         account = self.env["account.account"].search([
    #             ("code", "=", str(revenue_account))
    #         ], limit=1)

    #         if not account:
    #             errors.append(
    #                 f"Row {row_no}: Revenue Account '{revenue_account}' not found."
    #             )
    #             continue

    #         journal_rec = self.env["account.journal"].search([
    #             ("name", "=", journal),
    #             ("company_id", "=", self.env.company.id)
    #         ], limit=1)

    #         if not journal_rec:
    #             errors.append(
    #                 f"Row {row_no}: Journal '{journal}' not found."
    #             )
    #             continue

    #         payment_mode_rec = self.env["account.payment.mode"].search([
    #             ("payment_category", "=ilike", str(payment_mode).strip())
    #         ], limit=1)

    #         if not payment_mode_rec:
    #             errors.append(
    #                 f"Row {row_no}: Payment Mode '{payment_mode}' not found."
    #             )
    #             continue

    #         if payment_mode_rec not in journal_rec.allowed_payment_mode_ids:
    #             errors.append(
    #                 f"Row {row_no}: Payment Mode '{payment_mode}' is not allowed for Journal '{journal_rec.display_name}'."
    #             )
    #             continue

    #         values_list.append({
    #             "date": fields.Date.to_date(receipt_date),
    #             "partner_id": partner.id,
    #             "tin": tin,
    #             "segment1": segment1.id,
    #             "description": description,
    #             "amount": amount,
    #             "payment_mode_id": payment_mode_rec.id,
    #             "journal_id": journal_rec.id,              
    #             "revenue_account_id": account.id,
    #             "source_type": self.source_type,
    #             "state": "draft",
    #         })

    #     if errors:
    #         raise ValidationError("\n".join(errors))

    #     RevenueReceipt.create(values_list)

    #     return {
    #         "type": "ir.actions.client",
    #         "tag": "reload",
    #     }

    
    def action_import(self):
        self.ensure_one()

        if not self.file:
            raise ValidationError(_("Please upload an Excel file."))

        workbook = openpyxl.load_workbook(
            BytesIO(base64.b64decode(self.file)),
            data_only=True,
        )
        sheet = workbook.active

        expected_headers = [
            "Receipt Date", "Payer", "TIN", "Organization",
            "Revenue Account", "Payment Mode", "Journal",
            "Cheque Number", "External Ref No", "Amount",
            "Description", "Receipt Ref",
        ]

        headers = [(cell.value or "").strip() for cell in sheet[3]]
        if headers != expected_headers:
            raise ValidationError(
                _("Invalid template.\nExpected columns:\n%s")
                % ", ".join(expected_headers)
            )

        RevenueReceipt = self.env["revenue.receipt"]

        grouped = {}   # one entry per receipt
        errors = []

        for row_no, row in enumerate(
            sheet.iter_rows(min_row=4, values_only=True), start=4
        ):
            if not any(row):
                continue

            (
                receipt_date, payer, tin, organization, revenue_account,
                payment_mode, journal, cheque_number, external_ref_number,
                amount, description, receipt_ref,
            ) = row

            # ---------- mandatory fields ----------
            if not receipt_date:
                errors.append(f"Row {row_no}: Receipt Date required.")
                continue
            if not payer:
                errors.append(f"Row {row_no}: Payer required.")
                continue
            if not organization:
                errors.append(f"Row {row_no}: Organization required.")
                continue
            if not revenue_account:
                errors.append(f"Row {row_no}: Revenue Account required.")
                continue
            if not payment_mode:
                errors.append(f"Row {row_no}: Payment Mode required.")
                continue
            if not journal:
                errors.append(f"Row {row_no}: Journal required.")
                continue
            if amount is None or amount <= 0:
                errors.append(f"Row {row_no}: Amount must be greater than zero.")
                continue

            # ---------- payment mode rules ----------
            mode = str(payment_mode).strip().lower()

            if mode == "cash":
                if cheque_number:
                    errors.append(f"Row {row_no}: Cheque Number should be empty for Cash payment.")
                    continue
                if external_ref_number:
                    errors.append(f"Row {row_no}: External Ref No should be empty for Cash payment.")
                    continue
            elif mode == "cheque":
                if not cheque_number:
                    errors.append(f"Row {row_no}: Cheque Number is required for Cheque payment.")
                    continue
                if external_ref_number:
                    errors.append(f"Row {row_no}: External Ref No should be empty for Cheque payment.")
                    continue
            elif mode in ["eft", "rtgs", "neft", "card", "other"]:
                if not external_ref_number:
                    errors.append(f"Row {row_no}: External Ref No is required for {payment_mode} payment.")
                    continue
                if cheque_number:
                    errors.append(f"Row {row_no}: Cheque Number should be empty for {payment_mode} payment.")
                    continue

            # ---------- lookups ----------
            partner = self.env["res.partner"].search([("name", "=", payer)], limit=1)
            if not partner:
                errors.append(f"Row {row_no}: Payer '{payer}' not found.")
                continue

            segment1 = self.env["account.analytic.account"].search(
                [("code", "=", str(organization))], limit=1
            )
            if not segment1:
                errors.append(f"Row {row_no}: Organization '{organization}' not found.")
                continue

            account = self.env["account.account"].search(
                [("code", "=", str(revenue_account))], limit=1
            )
            if not account:
                errors.append(f"Row {row_no}: Revenue Account '{revenue_account}' not found.")
                continue

            journal_rec = self.env["account.journal"].search(
                [("name", "=", journal), ("company_id", "=", self.env.company.id)],
                limit=1,
            )
            if not journal_rec:
                errors.append(f"Row {row_no}: Journal '{journal}' not found.")
                continue

            payment_mode_rec = self.env["account.payment.mode"].search(
                [("payment_category", "=ilike", str(payment_mode).strip())],
                limit=1,
            )
            if not payment_mode_rec:
                errors.append(f"Row {row_no}: Payment Mode '{payment_mode}' not found.")
                continue

            # ---------- build the line ----------
            line_cmd = Command.create({
                "revenue_account_id": account.id,
                "description": description,
                "amount": amount,
            })

            # Same Receipt Ref = same receipt. Blank = its own receipt.
            ref = str(receipt_ref).strip() if receipt_ref else ""
            key = ref or f"row_{row_no}"

            date_value = fields.Date.to_date(receipt_date)
            signature = (
                date_value, partner.id, segment1.id, journal_rec.id,
                payment_mode_rec.id, cheque_number or "", external_ref_number or "",
            )

            if key in grouped:
                if grouped[key]["sig"] != signature:
                    errors.append(
                        f"Row {row_no}: header data differs from the other rows "
                        f"with Receipt Ref '{ref}'."
                    )
                    continue
                grouped[key]["vals"]["line_ids"].append(line_cmd)
            else:
                grouped[key] = {
                    "sig": signature,
                    "vals": {
                        "date": date_value,
                        "partner_id": partner.id,
                        "tin": tin,
                        "segment1": segment1.id,
                        "description": description,
                        "payment_mode_id": payment_mode_rec.id,
                        "journal_id": journal_rec.id,
                        "cheque_number": cheque_number,
                        "external_ref_number": external_ref_number,
                        "source_type": self.source_type,
                        "state": "draft",
                        "line_ids": [line_cmd],
                    },
                }

        if errors:
            raise ValidationError("\n".join(errors))

        RevenueReceipt.create([g["vals"] for g in grouped.values()])

        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }
    
    def action_import_old(self):
        self.ensure_one()

        if not self.file:
            raise ValidationError(_("Please upload an Excel file."))

        workbook = openpyxl.load_workbook(
            BytesIO(base64.b64decode(self.file)),
            data_only=True
        )

        sheet = workbook.active


        expected_headers = [
            "Receipt Date",
            "Payer",
            "TIN",
            "Organization",
            "Revenue Account",
            "Payment Mode",
            "Journal",
            "Cheque Number",
            "External Ref No",
            "Amount",
            "Description",
        ]


        headers = [
            (cell.value or "").strip()
            for cell in sheet[3]
        ]


        if headers != expected_headers:
            raise ValidationError(
                _("Invalid template.\nExpected columns:\n%s")
                % ", ".join(expected_headers)
            )


        RevenueReceipt = self.env["revenue.receipt"]

        values_list = []
        errors = []


        for row_no, row in enumerate(
            sheet.iter_rows(
                min_row=4,
                values_only=True
            ),
            start=4
        ):

            if not any(row):
                continue


            (
                receipt_date,
                payer,
                tin,
                organization,
                revenue_account,
                payment_mode,
                journal,
                cheque_number,
                external_ref_number,
                amount,
                description,
            ) = row



            # ----------------------------------------
            # Mandatory validations
            # ----------------------------------------

            if not receipt_date:
                errors.append(
                    f"Row {row_no}: Receipt Date required."
                )
                continue


            if not payer:
                errors.append(
                    f"Row {row_no}: Payer required."
                )
                continue


            if not organization:
                errors.append(
                    f"Row {row_no}: Organization required."
                )
                continue


            if not revenue_account:
                errors.append(
                    f"Row {row_no}: Revenue Account required."
                )
                continue


            if not payment_mode:
                errors.append(
                    f"Row {row_no}: Payment Mode required."
                )
                continue


            if not journal:
                errors.append(
                    f"Row {row_no}: Journal required."
                )
                continue


            if amount is None or amount <= 0:
                errors.append(
                    f"Row {row_no}: Amount must be greater than zero."
                )
                continue



            # ----------------------------------------
            # Payment Mode Rules
            # ----------------------------------------

            payment_mode_value = str(payment_mode).strip().lower()


            if payment_mode_value == "cash":

                if cheque_number:
                    errors.append(
                        f"Row {row_no}: Cheque Number should be empty for Cash payment."
                    )
                    continue


                if external_ref_number:
                    errors.append(
                        f"Row {row_no}: External Ref No should be empty for Cash payment."
                    )
                    continue



            elif payment_mode_value == "cheque":

                if not cheque_number:
                    errors.append(
                        f"Row {row_no}: Cheque Number is required for Cheque payment."
                    )
                    continue


                if external_ref_number:
                    errors.append(
                        f"Row {row_no}: External Ref No should be empty for Cheque payment."
                    )
                    continue



            elif payment_mode_value in [
                "eft",
                "rtgs",
                "neft",
                "card",
                "other",
            ]:

                if not external_ref_number:
                    errors.append(
                        f"Row {row_no}: External Ref No is required for {payment_mode} payment."
                    )
                    continue


                if cheque_number:
                    errors.append(
                        f"Row {row_no}: Cheque Number should be empty for {payment_mode} payment."
                    )
                    continue



            # ----------------------------------------
            # Partner
            # ----------------------------------------

            partner = self.env["res.partner"].search(
                [
                    ("name", "=", payer)
                ],
                limit=1
            )


            if not partner:
                errors.append(
                    f"Row {row_no}: Payer '{payer}' not found."
                )
                continue



            # ----------------------------------------
            # Organization
            # ----------------------------------------

            segment1 = self.env["account.analytic.account"].search(
                [
                    ("code", "=", str(organization))
                ],
                limit=1
            )


            if not segment1:
                errors.append(
                    f"Row {row_no}: Organization '{organization}' not found."
                )
                continue



            # ----------------------------------------
            # Revenue Account
            # ----------------------------------------

            account = self.env["account.account"].search(
                [
                    ("code", "=", str(revenue_account))
                ],
                limit=1
            )


            if not account:
                errors.append(
                    f"Row {row_no}: Revenue Account '{revenue_account}' not found."
                )
                continue



            # ----------------------------------------
            # Journal
            # ----------------------------------------

            journal_rec = self.env["account.journal"].search(
                [
                    ("name", "=", journal),
                    ("company_id", "=", self.env.company.id)
                ],
                limit=1
            )


            if not journal_rec:
                errors.append(
                    f"Row {row_no}: Journal '{journal}' not found."
                )
                continue



            # ----------------------------------------
            # Payment Mode
            # ----------------------------------------

            payment_mode_rec = self.env["account.payment.mode"].search(
                [
                    (
                        "payment_category",
                        "=ilike",
                        str(payment_mode).strip()
                    )
                ],
                limit=1
            )


            if not payment_mode_rec:
                errors.append(
                    f"Row {row_no}: Payment Mode '{payment_mode}' not found."
                )
                continue



           



            # ----------------------------------------
            # Create Values
            # ----------------------------------------

            values_list.append(
                {
                    "date": fields.Date.to_date(receipt_date),
                    "partner_id": partner.id,
                    "tin": tin,
                    "segment1": segment1.id,
                    "description": description,

                    "amount": amount,

                    "payment_mode_id": payment_mode_rec.id,
                    "journal_id": journal_rec.id,

                    "cheque_number": cheque_number,
                    "external_ref_number": external_ref_number,

                    "revenue_account_id": account.id,

                    "source_type": self.source_type,
                    "state": "draft",
                }
            )


        if errors:
            raise ValidationError(
                "\n".join(errors)
            )


        RevenueReceipt.create(values_list)


        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }

    



    