from odoo import models, fields,  _
import io
import base64
from odoo.exceptions import UserError,ValidationError

class DisbursementScheduleStaging(models.Model):
    _name = 'disbursement.schedule.staging'
    _description = 'Disbursement Schedule Staging'
    _rec_name = 'disbursement_ref_number'

    _inherit = ['mail.thread', 'mail.activity.mixin']

    disbursement_source = fields.Selection([
        ('LOAN', 'Loan'),
        ('GRANT', 'Grant')
    ],string="Source Type")

    source_reference_number = fields.Char(string="Source Ref No")

    disbursement_ref_number = fields.Char(string="Disbursement ID")

    disbursement_sequence = fields.Integer(string="Disbursement Seq")

    disbursement_year = fields.Char(string="Disbursement Year")

    disbursement_month = fields.Char(string="Disbursement Month")

    disbursement_currency = fields.Char()

    currency_id = fields.Many2one('res.currency')

    disbursement_amount = fields.Monetary(currency_field="currency_id",)

    time_stamp = fields.Datetime()

    account_id = fields.Many2one("account.account",string="Account",context={'show_parent_account':True})

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft',tracking=True)

    error_message = fields.Text()

    deposit_notification_ids = fields.One2many('deposit.notification.staging','disbursement_schedule_id',string='Deposit Notifications')

    deposit_notification_count = fields.Integer(compute='_compute_deposit_notification_count')

    exchange_rate = fields.Float(string="Exchange Rate")

    company_currency_id = fields.Many2one("res.currency",default=lambda self: self.env.company.currency_id,)

    disbursement_amount_lak = fields.Monetary(string="Converted Amount",currency_field="company_currency_id",)


    def _prepare_lak_amount(self):
        """
        Convert imported disbursement amount into LAK using
        res.currency.rate.
        """

        self.ensure_one()

        if not self.currency_id:
            raise ValidationError(_("Currency is missing."))

        company_currency = self.env.company.currency_id

        # Already LAK
        if self.currency_id == company_currency:
            self.exchange_rate = 1.0
            self.disbursement_amount_lak = self.disbursement_amount
            return

        rate = self.env["res.currency.rate"].search(
            [
                ("currency_id", "=", self.currency_id.id),
                ("name", "<=", fields.Date.today()),
            ],
            order="name desc",
            limit=1,
        )

        if not rate:
            raise ValidationError(_("No exchange rate found for %s")% self.disbursement_currency)

        # LAK per Unit
        lak_rate = rate.inverse_company_rate
        self.exchange_rate = lak_rate
        self.disbursement_amount_lak = (self.disbursement_amount * lak_rate)

        
    def _compute_deposit_notification_count(self):
        for rec in self:
            rec.deposit_notification_count = len(
                rec.deposit_notification_ids
            )

    def action_view_deposit_notifications(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Deposit Notifications',
            'res_model': 'deposit.notification.staging',
            'view_mode': 'list,form',
            'domain': [
                ('disbursement_schedule_id', '=', self.id)
            ],
            'target': 'current',
        }

    def action_validate(self):

        for rec in self:

            errors = []

            if not rec.disbursement_source:
                errors.append("Disbursement Source is required")

            if rec.disbursement_source not in ['LOAN','GRANT']:
                errors.append("Disbursement Source must be LOAN or GRANT")

            if not rec.source_reference_number:
                errors.append("Source Reference Number required")

            if not rec.disbursement_ref_number:
                errors.append("Disbursement Reference Number required")
            
            if not rec.account_id:
                errors.append("Account is required")

            if rec.disbursement_amount <= 0:
                errors.append("Amount must be greater than zero")
            
            # ---------------------------------------------
            # Currency Validation
            # ---------------------------------------------
            if not rec.currency_id:
                currency = False
                if not rec.disbursement_currency:
                    errors.append("Currency is required")

                else:
                    currency = self.env["res.currency"].search([("name", "=", rec.disbursement_currency.strip())],limit=1,)

                    if not currency:
                        errors.append(f"Currency '{rec.disbursement_currency}' does not exist")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.disbursement_currency}' is inactive")
                    else:
                        rec.currency_id = currency.id

            if errors:

                rec.write({
                    'state': 'error',
                    'error_message': '\n'.join(errors)
                })

            else:
                rec._prepare_lak_amount()
                rec.write({
                    'state': 'validated',
                    'error_message': False
                })

    def action_process(self):

        self.state = 'processed'

    
    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Disbursement",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "disbursement.schedule.staging",
                "default_upload_type": "disbursement",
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
        ws.title = "Disbursement Schedule Import"

        headers = [
            "Source Type",
            "Source Reference Number",
            "Disbursement Reference Number",
            "Disbursement Sequence",
            "Disbursement Year",
            "Disbursement Month",
            "Currency",
            "Disbursement Amount",
            "Account Code",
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
            ws.cell(row=row, column=4).value = rec.disbursement_sequence or ""
            ws.cell(row=row, column=5).value = rec.disbursement_year or ""
            ws.cell(row=row, column=6).value = rec.disbursement_month or ""
            ws.cell(row=row, column=7).value = rec.disbursement_currency or ""
            ws.cell(row=row, column=8).value = rec.disbursement_amount or 0

            ws.cell(row=row, column=9).value = (
                rec.account_id.code
                if rec.account_id
                else ""
            )

            ws.cell(row=row, column=10).value = (
                rec.time_stamp.strftime("%Y-%m-%d %H:%M:%S")
                if rec.time_stamp else ""
            )

            ws.cell(row=row, column=11).value = ""

            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Disbursement_Schedule_Import_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }