from odoo import models, fields, _
from odoo.exceptions import UserError,ValidationError
import io
import base64

class DepositNotificationStaging(models.Model):
    _name = 'deposit.notification.staging'
    _description = 'Deposit Notification Staging'
    _rec_name = 'disbursement_ref_number'

    _inherit = ['mail.thread', 'mail.activity.mixin']

    disbursement_source = fields.Selection([
        ('LOAN', 'Loan'),
        ('GRANT', 'Grant')
    ])

    source_reference_number = fields.Char()

    disbursement_ref_number = fields.Char()

    disbursement_seq = fields.Integer()

    deposit_bank_account = fields.Char()

    bank_deposit_reference = fields.Char()

    deposit_date = fields.Date()

    deposit_currency = fields.Char()

    currency_id = fields.Many2one('res.currency')

    deposit_amount = fields.Monetary(currency_field="currency_id",)

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft',tracking=True)

    error_message = fields.Text()

    disbursement_schedule_id = fields.Many2one('disbursement.schedule.staging',string='Disbursement Schedule')

    company_currency_id = fields.Many2one("res.currency",default=lambda self: self.env.company.currency_id,)

    deposit_amount_converted = fields.Monetary(string="Amount",currency_field="company_currency_id",)



    def action_validate(self):

        for rec in self:

            errors = []

            if not rec.disbursement_ref_number:
                errors.append(
                    "Disbursement Reference Number required"
                )

            if not rec.deposit_bank_account:
                errors.append(
                    "Deposit Bank Account required"
                )

            if not rec.deposit_date:
                errors.append(
                    "Deposit Date required"
                )

            if rec.deposit_amount <= 0:
                errors.append(
                    "Deposit Amount must be greater than zero"
                )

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
            

    def _link_disbursement_schedule(self):

        for rec in self:
            disbursement = self.env['disbursement.schedule.staging'].search([('source_reference_number', '=', rec.source_reference_number),
                                                                            ('disbursement_sequence', '=', rec.disbursement_seq)
                                                                        ], limit=1)
            if disbursement:

                rec.disbursement_schedule_id = disbursement.id        
                

    def action_process(self):

        self.state = 'processed'
    

    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Deposit Notification",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "deposit.notification.staging",
                "default_upload_type": "deposit",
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
        ws.title = "Deposit Notifications"

        headers = [

            "Source Type",
            "Source Reference Number",
            "Disbursement Reference Number",
            "Disbursement Sequence",
            "Deposit Bank Account",
            "Bank Deposit Reference",
            "Deposit Date",
            "Deposit Currency",
            "Deposit Amount",
            "Timestamp",
            "Import Status",

        ]

        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2

        records = self.search([])

        for rec in records:

            ws.cell(row=row, column=1).value = rec.disbursement_source or ""
            ws.cell(row=row, column=2).value = rec.source_reference_number or ""
            ws.cell(row=row, column=3).value = rec.disbursement_ref_number or ""
            ws.cell(row=row, column=4).value = rec.disbursement_seq or ""
            ws.cell(row=row, column=5).value = rec.deposit_bank_account or ""
            ws.cell(row=row, column=6).value = rec.bank_deposit_reference or ""
            ws.cell(row=row, column=7).value = rec.deposit_date or ""
            ws.cell(row=row, column=8).value = rec.deposit_currency or ""
            ws.cell(row=row, column=9).value = rec.deposit_amount or 0

            ws.cell(row=row, column=10).value = (
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                if rec.timestamp else ""
            )

            ws.cell(row=row, column=11).value = ""

            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({

            "name": "Deposit_Notification_Template.xlsx",

            "type": "binary",

            "datas": base64.b64encode(output.read()),

            "mimetype":
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",

        })

        return {

            "type": "ir.actions.act_url",

            "url": "/web/content/%s?download=true" % attachment.id,

            "target": "self",

        }