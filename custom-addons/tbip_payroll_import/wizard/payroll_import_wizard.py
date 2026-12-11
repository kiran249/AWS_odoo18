from odoo import models, fields,api,_
import base64
import io

from openpyxl import load_workbook,Workbook
from odoo.exceptions import ValidationError
from openpyxl.styles import (
    Font,
    PatternFill,
    Border,
    Side,
    Alignment,
    Protection,
)

from datetime import date, datetime

def _parse_date(value):
    """Return a date from a real Excel date or a DD/MM/YYYY style text. Empty gives False."""
    if value in (None, ""):
        return False
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(text)

def _to_float(value):
    """Convert a cell value to float. Empty means 0. Raises ValueError if not a number."""
    if value in (None, ""):
        return 0.0
    return float(str(value).replace(",", "").strip() or 0)
def _norm(text):
    """Collapse every kind of whitespace and drop zero-width characters, ignore case."""
    return " ".join(str(text or "").replace("\u200b", "").split()).casefold()

from openpyxl.utils import get_column_letter
class PayrollImportWizard(models.TransientModel):
    _name = "payroll.import.wizard"
    _description = "Payroll Import Wizard"

    payroll_import_id = fields.Many2one(
        "payroll.import",
        string="Payroll Import",
        required=True,
    )

    template = fields.Binary(
        string="Upload Excel File",
        required=True,
    )

    template_name = fields.Char()

    state = fields.Selection([
    ("upload", "Upload"),
    ("error", "Error"),
    ], default="upload")

    error_count = fields.Integer()

    error_file = fields.Binary()

    error_file_name = fields.Char()
    
    def action_import(self):
        self.ensure_one()

        if not self.template:
            raise ValidationError(_("Please upload an Excel file."))

        file_data = base64.b64decode(self.template)

        try:
            workbook = load_workbook(io.BytesIO(file_data), data_only=True)
        except Exception:
            raise ValidationError(_("Invalid Excel file."))

        sheet = workbook.active

        payroll = self.payroll_import_id
        company = payroll.company_id or self.env.company

        # ------------------------------------------------------------------
        # Dynamic segment headers (segment1 is not in the sheet)
        # ------------------------------------------------------------------
        segment_headers, enabled_segments = payroll._sheet_segments()

        # ------------------------------------------------------------------
        # Salary accounts (same accounts and order as the export)
        # ------------------------------------------------------------------
        accounts = payroll.account_ids.with_company(company).sorted(lambda a: a.code or "")
        if not accounts:
            raise ValidationError(
                _("No salary accounts are set on this payroll. Export the template first.")
            )

        fixed_before = ["Fiscal Year", "Date", "Employee No", *segment_headers]
        fixed_after = [
            "Tax Deduction", "From Employee", "From Employer", "Loan Repayment",
            "Net Salary Payable", "Bank Account",
        ]
        account_headers = [f"{a.code} {a.name}" for a in accounts]

        # still used for the error file
        expected_headers = [*fixed_before, *account_headers, *fixed_after]

        headers = [str(cell.value) if cell.value is not None else "" for cell in sheet[1]]
        while headers and not headers[-1].strip():          # ignore trailing empty header cells
            headers.pop()

        # (kind, label, code): account columns are matched on the account code only
        expected = (
            [("fixed", h, None) for h in fixed_before]
            + [("account", f"{a.code} {a.name}", (a.code or "").strip()) for a in accounts]
            + [("fixed", h, None) for h in fixed_after]
        )

        problems = []
        for idx, (kind, label, code) in enumerate(expected):
            found = headers[idx] if idx < len(headers) else ""
            if kind == "account":
                found_code = (_norm(found).split(" ") or [""])[0]
                ok = found_code == _norm(code)
            else:
                ok = _norm(found) == _norm(label)
            if not ok:
                problems.append(_(
                    "Column %(col)s: expected '%(exp)s', found '%(found)s'.",
                    col=get_column_letter(idx + 1), exp=label, found=found.strip(),
                ))
        if len(headers) > len(expected):
            problems.append(_(
                "The file has %(found)s columns, the template has %(exp)s.",
                found=len(headers), exp=len(expected),
            ))

        if problems:
            raise ValidationError(
                _("Invalid template. Please download the latest Payroll Import Template.")
                + "\n\n" + "\n".join(problems[:6])
            )

        # ------------------------------------------------------------------
        # Column positions (0 based)
        # ------------------------------------------------------------------
        segment_count = len(enabled_segments)

        account_start = 3 + segment_count
        tax_col = account_start + len(accounts)
        emp_col = tax_col + 1
        empr_col = tax_col + 2
        loan_col = tax_col + 3                                  
        net_col = tax_col + 4                                   
        bank_col = tax_col + 5                                 

        # ------------------------------------------------------------------
        # Lookups
        # ------------------------------------------------------------------
        errors = []
        valid_rows = []

        analytic_obj = self.env["account.analytic.account"]
        employee_obj = self.env["hr.employee"]
        fiscal_year_obj = self.env["account.fiscal.year"]
        bank_obj = self.env["res.partner.bank"]

        # the payroll organization and everything under it
        allowed_org_ids = set(analytic_obj.search(
            [("id", "child_of", payroll.segment1.id)]).ids)

        for row_no in range(2, sheet.max_row + 1):

            row = [cell.value for cell in sheet[row_no]]

            if not any(row):
                continue

            # short rows: pad so every column index below exists
            if len(row) < len(expected_headers):
                row += [None] * (len(expected_headers) - len(row))

            row_errors = []

            fiscal_year = False
            if row[0]:
                fiscal_year = fiscal_year_obj.search([
                    ("name", "=", str(row[0]).strip())
                ], limit=1)

                if not fiscal_year:
                    row_errors.append("Fiscal Year not found")

            # ----------------------------------------------------------
            # Employee: must exist, be active, not a pensioner, and belong
            # to the payroll organization (or one of its children)
            # ----------------------------------------------------------
            employee = False
            employee_code = str(row[2]).strip() if row[2] else ""

            if not employee_code:
                row_errors.append("Employee No is required")
            else:
                employee = employee_obj.search([
                    ("employee_no", "=", employee_code)
                ], limit=1)

                if not employee:
                    row_errors.append(f"Employee {employee_code} not found")
                else:
                    if employee.is_pensioner:
                        row_errors.append(f"Employee {employee_code} is a pensioner")
                    elif (employee.state != "active"
                        or employee.sub_status_id.status_type != "active"):
                        row_errors.append(f"Employee {employee_code} is not active")

                    if employee.segment1.id not in allowed_org_ids:
                        row_errors.append(
                            f"Employee {employee_code} belongs to "
                            f"{employee.segment1.display_name or 'no organization'}, "
                            f"which is not under {payroll.segment1.display_name}"
                        )

            try:
                date_value = _parse_date(row[1])
            except ValueError:
                date_value = False
                row_errors.append("Invalid Date (use DD/MM/YYYY)")

            vals = {
                "payroll_import_id": payroll.id,
                "fiscal_year_id": fiscal_year.id if fiscal_year else False,
                "date": date_value,
                "employee_id": employee.id if employee else False,
                # organization comes from the employee, not from the sheet
                "segment1": employee.segment1.id if employee else False,
            }

            # ----------------------------------------------------------
            # Dynamic Segments (segment2 and above)
            # ----------------------------------------------------------
            for index, field_name in enumerate(enabled_segments):

                col = 3 + index
                segment = False

                if row[col]:
                    segment = analytic_obj.search([
                        ("code", "=", str(row[col]).strip())
                    ], limit=1)

                    if not segment:
                        row_errors.append(f"{segment_headers[index]} not found")

                vals[field_name] = segment.id if segment else False

            # ----------------------------------------------------------
            # Salary component amounts -> {"<account_id>": amount}
            # ----------------------------------------------------------
            components = {}
            for idx, account in enumerate(accounts):
                value = row[account_start + idx]
                try:
                    amount = _to_float(value)
                except ValueError:
                    row_errors.append(f"Invalid amount for {account.code} {account.name}")
                    continue
                if amount:
                    components[str(account.id)] = amount    

            # ----------------------------------------------------------
            # Bank
            # ----------------------------------------------------------
            bank = False

            if row[bank_col]:
                bank = bank_obj.search([
                    ("acc_number", "=", str(row[bank_col]).strip())
                ], limit=1)

                if not bank:
                    row_errors.append("Bank Account not found")

            # ----------------------------------------------------------
            # Other amounts
            # ----------------------------------------------------------
            try:
                tax = _to_float(row[tax_col])
            except ValueError:
                tax = 0
                row_errors.append("Invalid Tax Deduction")

            try:
                emp_cont = _to_float(row[emp_col])
            except ValueError:
                emp_cont = 0
                row_errors.append("Invalid Employee Contribution")

            try:
                empr_cont = _to_float(row[empr_col])
            except ValueError:
                empr_cont = 0
                row_errors.append("Invalid Employer Contribution")

             # Loan Repayment (needs tax and emp_cont, so it goes after them)
            try:
                loan = _to_float(row[loan_col])
            except ValueError:
                loan = 0
                row_errors.append("Invalid Loan Repayment")
            if loan < 0:
                row_errors.append("Loan Repayment cannot be negative")
            if components and loan > sum(components.values()) - tax - emp_cont:
                row_errors.append("Loan Repayment exceeds the net salary before loan") 
                
            try:
                net = _to_float(row[net_col])
            except ValueError:
                net = 0
                row_errors.append("Invalid Net Salary")

            vals.update({
                "component_json": components or False,     # gross_pay is computed from this
                "tax_deduction": tax,
                "employee_contribution": emp_cont,
                "employer_contribution": empr_cont,
                "loan_repayment": loan,
                "net_salary_payable": net,
                "bank_account_id": bank.id if bank else False,
            })

            if row_errors:
                errors.append({
                    "row": row_no,
                    "data": row,
                    "error": ", ".join(row_errors),
                })
                continue

            valid_rows.append({
                "employee": employee,
                "vals": vals,
            })

        # --------------------------------------------------------------
        # Error File: any error blocks the whole import
        # --------------------------------------------------------------
        if errors:

            error_book = Workbook()
            error_sheet = error_book.active
            error_sheet.title = "Import Errors"

            header_fill = PatternFill(fill_type="solid", fgColor="4472C4")
            error_fill = PatternFill(fill_type="solid", fgColor="C00000")
            header_font = Font(bold=True, color="FFFFFF")
            error_font = Font(bold=True, color="FFFFFF")

            thin = Side(style="thin", color="D9D9D9")
            border = Border(left=thin, right=thin, top=thin, bottom=thin)
            center = Alignment(horizontal="center", vertical="center")

            for col, head in enumerate(expected_headers, 1):
                cell = error_sheet.cell(row=1, column=col)
                cell.value = head
                cell.fill = header_fill
                cell.font = header_font
                cell.border = border
                cell.alignment = center

            error_col = len(expected_headers) + 1

            cell = error_sheet.cell(row=1, column=error_col)
            cell.value = "Validation Error"
            cell.fill = error_fill
            cell.font = error_font
            cell.border = border
            cell.alignment = center

            error_sheet.freeze_panes = "A2"

            r = 2

            for err in errors:
                for c, value in enumerate(err["data"], 1):
                    cell = error_sheet.cell(row=r, column=c)
                    cell.value = value
                    cell.border = border

                cell = error_sheet.cell(row=r, column=error_col)
                cell.value = err["error"]
                cell.border = border

                r += 1

            for column in error_sheet.columns:
                length = max(len(str(c.value)) if c.value else 0 for c in column)
                error_sheet.column_dimensions[
                    get_column_letter(column[0].column)
                ].width = min(max(length + 4, 15), 40)

            error_sheet.column_dimensions[get_column_letter(error_col)].width = 60

            output = io.BytesIO()
            error_book.save(output)
            output.seek(0)

            self.write({
                "state": "error",
                "error_count": len(errors),
                "error_file": base64.b64encode(output.read()),
                "error_file_name": "Payroll_Import_Errors.xlsx",
            })

            return {
                "type": "ir.actions.act_window",
                "res_model": "payroll.import.wizard",
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }

        # --------------------------------------------------------------
        # Create / Update
        # --------------------------------------------------------------
        Line = self.env["payroll.import.line"]

        for item in valid_rows:

            line = Line.search([
                ("payroll_import_id", "=", payroll.id),
                ("employee_id", "=", item["employee"].id),
            ], limit=1)

            if line:
                line.write(item["vals"])
            else:
                Line.create(item["vals"])

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Success"),
                "message": _("Payroll imported successfully."),
                "type": "success",
            },
        }
  

    def action_back_to_upload(self):
        self.write({
            "state": "upload",
            "error_count": 0,
            "error_file": False,
            "error_file_name": False,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "payroll.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }