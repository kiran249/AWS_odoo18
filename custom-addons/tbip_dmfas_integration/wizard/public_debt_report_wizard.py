import base64
import io
import re

from odoo import models, fields, _
from odoo.exceptions import UserError



class PublicDebtReportWizard(models.TransientModel):
    _name = 'public.debt.report.wizard'
    _description = 'Public Debt Report Wizard'

    loan_reference_number = fields.Selection(
        selection='_get_loan_references',
        string="Contract ID",
        required=False,
    )

    debt_detail_id = fields.Many2one(
        'debt.details', string="Loan", required=True,
        domain="[('schedule_ids.state', '=', 'processed')]")

    def _get_loan_references(self):
        self.env.cr.execute("""
            SELECT DISTINCT loan_reference_number
              FROM debt_schedule_staging
             WHERE state = 'processed'
               AND loan_reference_number IS NOT NULL
          ORDER BY 1
        """)
        return [(r[0], r[0]) for r in self.env.cr.fetchall()]

    # ------------------------------------------------------------------
    # Collect data from the models
    # ------------------------------------------------------------------
    def _get_report_data(self):
        self.ensure_one()
        loan = self.debt_detail_id

        schedules = loan.schedule_ids.filtered(
            lambda s: s.state == 'processed'
        ).sorted(lambda s: (s.expected_repayment_date, s.id))
        if not schedules:
            raise UserError(_("No processed Debt Schedule found for Loan '%s'.") % loan.name)

        currency = loan.currency_id or schedules[0].currency_id
        contract_value = loan.loan_amount
        actual_disbursement = loan.deposit_amount

        # Term and agreement date from the loan master (schedules as fallback)
        start = loan.loan_start_date or schedules[0].expected_repayment_date
        end = (loan.loan_end_date or loan.maturity_date
               or schedules[-1].expected_repayment_date)
        years = round((end - start).days / 365.25, 1) if start and end else 0
        term_text = "%s years (%s to %s)" % (
            years,
            start.strftime("%d-%b-%y") if start else "",
            end.strftime("%d-%b-%y") if end else "",
        )
        agreement_date = loan.loan_start_date.strftime("%d-%b-%y") if loan.loan_start_date else ""
        interest_rate = "%g %%" % loan.interest_rate if loan.interest_rate else ""

        # Repayments per year, calculated from the gap between instalments
        per_year = ""
        if len(schedules) >= 2:
            d1 = schedules[0].expected_repayment_date
            d2 = schedules[1].expected_repayment_date
            gap_months = (d2.year - d1.year) * 12 + (d2.month - d1.month)
            if gap_months > 0:
                per_year = round(12 / gap_months, 2)

        # Table rows
        rows = []
        balance = contract_value
        for no, s in enumerate(schedules, start=1):
            principal = s.due_principal_amount
            interest = s.due_interest_amount
            rows.append({
                'no': no,
                'date': s.expected_repayment_date,
                'balance': balance,
                'principal': principal,
                'interest': interest,
                'total': principal + interest,
            })
            balance -= principal

        return {
            'loan_ref': loan.name,
            'currency': currency.name or "",
            'contract_value': contract_value,
            'agreement_date': agreement_date,
            'interest_rate': interest_rate,
            'actual_disbursement': actual_disbursement,
            'term_text': term_text,
            'per_year': per_year,
            'rows': rows,
            'total_principal': sum(r['principal'] for r in rows),
            'total_interest': sum(r['interest'] for r in rows),
            'total_repayment': sum(r['total'] for r in rows),
        }
    
    # ------------------------------------------------------------------
    # Build the xlsx
    # ------------------------------------------------------------------
    def action_print_xlsx(self):
        self.ensure_one()
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise UserError(_("openpyxl library is required."))

        data = self._get_report_data()
        cur = data['currency']

        wb = Workbook()
        ws = wb.active
        ws.title = re.sub(r'[\[\]\:\*\?\/\\]', '-', data['loan_ref'])[:31]

        bold = Font(bold=True)
        thin = Side(style='thin')
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        head_fill = PatternFill("solid", fgColor="D9E1F2")
        money = '#,##0.00'

        # Title
        ws['A1'] = "PUBLIC DEBT REPORT - %s" % data['loan_ref']
        ws['A1'].font = Font(bold=True, size=14)
        ws.merge_cells('A1:F1')

        # Header block: label (A:B) | unit (C) | value (D)
        header = [
            ("Contract value:", cur, data['contract_value']),
            ("Date of master agreement:", "", data['agreement_date']),
            ("Interest rates:", "Annual", data['interest_rate']),
            ("Term (duration) of contract:", "", data['term_text']),
            ("Actual disbursement:", cur, data['actual_disbursement']),
            ("Repayment:", "Times/Year", data['per_year']),
            ("Late payment fee:", "Annual rate (of arrears)", ""),
        ]
        row = 3
        for label, unit, value in header:
            ws.cell(row=row, column=1, value=label).font = bold
            ws.cell(row=row, column=3, value=unit)
            c = ws.cell(row=row, column=4, value=value)
            if isinstance(value, (int, float)) and unit == cur:
                c.number_format = money
            c.alignment = Alignment(horizontal='left')
            row += 1

        # Table header
        row += 1
        titles = ["No", "Payment Date", "Outstanding Balance",
                  "Principal", "Interest", "Total repayment"]
        for col, t in enumerate(titles, start=1):
            c = ws.cell(row=row, column=col, value=t)
            c.font = bold
            c.fill = head_fill
            c.border = border
            c.alignment = Alignment(horizontal='center')
        first_data_row = row + 1

        # Table body
        for r in data['rows']:
            row += 1
            values = [r['no'], r['date'], r['balance'],
                      r['principal'], r['interest'], r['total']]
            for col, v in enumerate(values, start=1):
                c = ws.cell(row=row, column=col, value=v)
                c.border = border
                if col == 2:
                    c.number_format = 'DD-MMM-YY'
                    c.alignment = Alignment(horizontal='center')
                elif col >= 3:
                    c.number_format = money
        last_data_row = row

        # Totals row
        row += 1
        ws.cell(row=row, column=1, value="Total").font = bold
        for col in (4, 5, 6):
            letter = get_column_letter(col)
            c = ws.cell(
                row=row, column=col,
                value="=SUM(%s%s:%s%s)" % (letter, first_data_row, letter, last_data_row))
            c.font = bold
            c.number_format = money
        for col in range(1, 7):
            ws.cell(row=row, column=col).border = border

        # Column widths
        for col, width in zip("ABCDEF", (30, 16, 22, 22, 18, 20)):
            ws.column_dimensions[col].width = width

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env['ir.attachment'].create({
            'name': "Public_Debt_Report_%s.xlsx" % data['loan_ref'],
            'type': 'binary',
            'datas': base64.b64encode(output.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }
    

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref(
            'tbip_dmfas_integration.action_report_public_debt'
        ).report_action(self)