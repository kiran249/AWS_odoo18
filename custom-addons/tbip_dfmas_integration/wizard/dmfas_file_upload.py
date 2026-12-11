import base64
import io
import logging
import uuid
from datetime import datetime

from odoo import models, fields, _
from odoo.exceptions import UserError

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
        ('schedule', 'Debt Service Schedule'),
        ('disbursement', 'Disbursement Schedule'),
        ('deposit', 'Deposit Notification'),
        ('payment_request', 'Payment Request'),
    ], string='Upload Type', required=True)

    upload_file = fields.Binary(string='Excel File', required=True)
    file_name = fields.Char(string='File Name')

    # ── Expected Excel columns per upload type ────────────────────────
    COLUMN_MAP = {
        'lender': [
            'Lender_Granter_ID', 'Legal_Name', 'Party_Type', 'Relationship_Type',
            'Country_Code', 'Addr_Line1', 'Addr_Line2', 'City', 'Postal_Code',
            'E-mail', 'Mobile_no', 'Telephone', 'Fax', 'Website',
            'Preferred_Payment_Method', 'Bank_Name', 'Bank_country', 'Bank_SWIFT',
            'Bank_Account_No', 'Bank_IBAN', 'Account_Currency',
            'Intermediary_Bank_Country', 'Intermediary_Bank_Name',
            'Intermediary_Bank_SWIFT', 'Record_Timestamp',
        ],
        'schedule': [
            'Schedule_ID', 'Contract_ID', 'Due_Date', 'Expected_Repayment_Date',
            'Currency', 'Due_Principal', 'Due_Interest', 'Due_Penalty',
            'Record_Timestamp',
        ],
        'disbursement': [
            'Source_Type', 'Source_Ref_No', 'Disbursement_ID', 'Disbursement_Seq',
            'Disbursement_Year', 'Disbursement_Month', 'Currency', 'Amount',
            'Record_Timestamp',
        ],
        'deposit': [
            'Source_Type', 'Source_Ref_No', 'Disbursement_ID',
            'disbursement_sequence', 'Deposit_Bank_Account', 'Bank_Deposit_Ref',
            'Deposit_Date', 'Deposit_Currency', 'Deposit_Amount', 'Record_Timestamp',
        ],
        'payment_request': [
            'Schedule_ID', 'Contract_ID', 'Due_Date', 'Creditor_Name',
            'Creditor_Country', 'Creditor_Address', 'Beneficiary_Bank_Name',
            'Beneficiary_Branch', 'Beneficiary_SWIFT', 'Beneficiary_Account_No',
            'Beneficiary_IBAN', 'Currency', 'Principal_Amount', 'Interest_Amount',
            'Penalty_Amount', 'Total_Amount', 'Record_Timestamp',
        ],
    }

    # ── Natural key per type for duplicate detection (VR-07) ──────────
    NATURAL_KEY = {
        'lender':          'Lender_Granter_ID',
        'schedule':        'Schedule_ID',
        'disbursement':    'Disbursement_ID',
        'deposit':         'Disbursement_ID',
        'payment_request': 'Schedule_ID',
    }

   
    # ─────────────────────────────────────────────────────────────────
    #  MAIN UPLOAD ACTION
    # ─────────────────────────────────────────────────────────────────
    def action_upload(self):
        self.ensure_one()
        trace_id = str(uuid.uuid4())[:8].upper()

        # 0. openpyxl guard
        if not openpyxl:
            raise UserError(_(
                "Python library 'openpyxl' is not installed.\n"
                "Run: pip3 install openpyxl --break-system-packages"
            ))

        # 1. File provided
        if not self.upload_file:
            raise UserError(_("Please upload an Excel file before proceeding."))

        file_name = self.file_name or ''
        if not file_name.lower().endswith(('.xlsx', '.xls')):
            raise UserError(_("Only Excel files (.xlsx / .xls) are supported."))

        # 2. Decode and open workbook
        try:
            file_data = base64.b64decode(self.upload_file)
            workbook = openpyxl.load_workbook(
                io.BytesIO(file_data), read_only=True, data_only=True
            )
            sheet = workbook.active
        except Exception as e:
            raise UserError(_("Could not read the Excel file.\nError: %s") % str(e))

        # 3. Read header and data rows
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            raise UserError(_("The uploaded file is empty."))

        header = [str(c).strip() if c is not None else '' for c in rows[0]]
        data_rows = rows[1:]

        if not data_rows:
            raise UserError(_("The file has a header row but no data rows."))

        try:

            file_content = base64.b64decode(
                self.upload_file
            )

            workbook = openpyxl.load_workbook(
                io.BytesIO(file_content),
                data_only=True
            )

            sheet = workbook.active

            if self.upload_type == 'lender':
                self._import_lenders(sheet)

            elif self.upload_type == 'schedule':
                self._import_schedules(sheet)

            elif self.upload_type == 'disbursement':
                self._import_disbursements(sheet)

            elif self.upload_type == 'deposit':
                self._import_deposits(sheet)

            elif self.upload_type == 'payment_request':
                self._import_payment_requests(sheet)

        except Exception as e:

            _logger.exception(
                'Excel Upload Failed'
            )

            raise UserError(
                _('Upload failed:\n%s') % str(e)
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('File uploaded successfully'),
                'type': 'success',
                'sticky': False,
            }
        }
    

    def _import_lenders(self, sheet):

        for row in sheet.iter_rows(
            min_row=2,
            values_only=True
        ):

            self.env[
                'lender.granter.staging'
            ].create({

                'entity_reference_id': row[0],
                'legal_name': row[1],
                'country_code': row[2],
                'email': row[3],
                'state': 'draft',
            })
    
    def _import_schedules(self, sheet):

        created_count = 0

        for row in sheet.iter_rows(
            min_row=2,
            values_only=True
        ):

            debt_service_schedule_id = row[0]

            if not debt_service_schedule_id:
                continue

            existing = self.env[
                'debt.schedule.staging'
            ].search([
                ('debt_service_schedule_id', '=', debt_service_schedule_id)
            ], limit=1)

            if existing:
                continue

            self.env[
                'debt.schedule.staging'
            ].create({

                'debt_service_schedule_id': row[0],

                'loan_reference_number': row[1],

                'due_principal_amount': row[2] or 0.0,

                'due_interest_amount': row[3] or 0.0,

                'due_penalty_amount': row[4] or 0.0,

                'state': 'draft',
            })

            created_count += 1

        _logger.info(
            "Imported %s debt schedules",
            created_count
        )

    
    def _import_disbursements(self, sheet):

        created_count = 0

        for row in sheet.iter_rows(
            min_row=2,
            values_only=True
        ):

            disbursement_ref_number = row[1]

            if not disbursement_ref_number:
                continue

            existing = self.env[
                'disbursement.schedule.staging'
            ].search([
                ('disbursement_ref_number', '=', disbursement_ref_number)
            ], limit=1)

            if existing:
                continue

            self.env[
                'disbursement.schedule.staging'
            ].create({

                'source_reference_number': row[0],

                'disbursement_ref_number': row[1],

                'state': 'draft',
            })

            created_count += 1

        _logger.info(
            "Imported %s disbursement schedules",
            created_count
        )

    def _import_payment_requests(self, sheet):

        created_count = 0

        for row in sheet.iter_rows(
            min_row=2,
            values_only=True
        ):

            debt_service_schedule_id = row[0]

            if not debt_service_schedule_id:
                continue

            existing = self.env[
                'payment.request.staging'
            ].search([
                ('debt_service_schedule_id', '=', debt_service_schedule_id)
            ], limit=1)

            if existing:
                continue

            self.env[
                'payment.request.staging'
            ].create({

                'debt_service_schedule_id': row[0],

                'loan_reference_number': row[1],

                'principal_amount': row[2] or 0.0,

                'interest_amount': row[3] or 0.0,

                'penalty_amount': row[4] or 0.0,

                'state': 'draft',
            })

            created_count += 1

        _logger.info(
            "Imported %s payment requests",
            created_count
        )
    
    def _import_deposits(self, sheet):

        created_count = 0

        for row in sheet.iter_rows(
            min_row=2,
            values_only=True
        ):

            disbursement_ref_number = row[1]

            if not disbursement_ref_number:
                continue

            existing = self.env[
                'deposit.notification.staging'
            ].search([
                ('disbursement_ref_number', '=', disbursement_ref_number)
            ], limit=1)

            if existing:
                continue

            self.env[
                'deposit.notification.staging'
            ].create({

                'source_reference_number': row[0],

                'disbursement_ref_number': row[1],

                'state': 'draft',
            })

            created_count += 1

        _logger.info(
            "Imported %s deposit notifications",
            created_count
        )