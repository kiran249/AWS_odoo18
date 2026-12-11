import base64
import io
from datetime import datetime
from functools import lru_cache

import pandas as pd

from odoo import models, fields, _
from odoo.exceptions import UserError, ValidationError

MAX_ERRORS_SHOWN = 50

DATE_FORMATS = (
    '%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d',
    '%d %m %Y', '%Y-%m-%d %H:%M:%S',
)
# Excel column -> internal key
COLUMN_MAP = {
    'Employee Name': 'name',
    'Employee ID': 'employee_no',
    'National ID': 'national_id',
    'Employee Type': 'employee_type',
    'Department': 'department_code',
    'Designation': 'designation',
    'Date of Joining': 'joining_date_text',
    'Bank Name': 'bank_name',
    'Branch': 'branch',
    'Account Number': 'account_number',
}
EMPLOYEE_TYPE_MAP = {
        'permanent': 'permanent',
        'part time': 'part_time',
        'part_time': 'part_time',
        }

# key -> (label, model, field) for duplicate checks in the file and the database
UNIQUE_FIELDS = {
    'employee_no': ('Employee ID', 'hr.employee', 'employee_no'),
    'national_id': ('National ID', 'hr.employee', 'identification_id'),
    'account_number': ('Account Number', 'res.partner.bank', 'acc_number'),
}
@staticmethod
def _employee_type_key(text):
    """Return the selection key for a sheet value, or False if it is not allowed."""
    return EMPLOYEE_TYPE_MAP.get((text or '').strip().casefold(), False)

@lru_cache(maxsize=None)
def _parse_date(text):
    """Parse a date string. Returns False for empty text, raises ValueError if invalid."""
    if not text:
        return False
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    raise ValueError(text)


class EmployeeImportWizard(models.TransientModel):
    _name = 'employee.import.wizard'
    _description = 'Employee Master Import Wizard'

    file_data = fields.Binary(
        string='Import File',
        required=True
    )

    file_name = fields.Char()

    # def action_download_template(self):
    #     return {
    #         'type': 'ir.actions.act_url',
    #         'url': '/employee_import/template',
    #         'target': 'self',
    #     }
    def _read_sheet(self):
        """Return a cleaned DataFrame: all text, stripped, empty rows removed.
        The original Excel row number is kept in a 'row_number' column."""
        try:
            raw = pd.read_excel(
                io.BytesIO(base64.b64decode(self.file_data)), dtype=str)
            raw.columns = raw.columns.str.strip()
        except Exception as error:
            raise ValidationError(_("Unable to read file.\n%s") % error)

        missing = [c for c in COLUMN_MAP if c not in raw.columns]
        if missing:
            raise ValidationError(_("Missing columns:\n%s") % ", ".join(missing))

        sheet = (
            raw[list(COLUMN_MAP)]
            .rename(columns=COLUMN_MAP)
            .fillna('')
            .apply(lambda column: column.str.strip())
        )
        sheet['row_number'] = sheet.index + 2          # header + 1-based
        return sheet[(sheet.drop(columns='row_number') != '').any(axis=1)]
    
    

    

    # ------------------------------------------------------------------
    # Validation (creates nothing)
    # ------------------------------------------------------------------
    def _validate_sheet(self, sheet):
        """Return (errors_by_row, departments, banks). errors_by_row: {row_number: [messages]}."""
        errors = {}

        def add_error(row_number, message):
            errors.setdefault(row_number, []).append(message)

        # required fields
        for key, label in (('name', _("Employee Name")), ('employee_no', _("Employee ID"))):
            for row_number in sheet.loc[sheet[key] == '', 'row_number']:
                add_error(row_number, _("%s is required.") % label)

        # employee type
        for row_number, employee_type in zip(sheet['row_number'], sheet['employee_type']):
            if not _employee_type_key(employee_type):
                add_error(row_number, _("Employee Type must be Permanent or Part Time."))

        # dates
        for row_number, text in zip(sheet['row_number'], sheet['joining_date_text']):
            try:
                _parse_date(text)
            except ValueError:
                add_error(row_number, _("Invalid Date of Joining '%s'. Use DD/MM/YYYY.") % text)

        # unique values: duplicates inside the file, then against the database
        for key, (label, model_name, field_name) in UNIQUE_FIELDS.items():
            lowered = sheet[key].str.casefold()
            filled = lowered != ''

            in_file = lowered[filled & lowered.duplicated(keep=False)]
            for _value, row_indexes in in_file.groupby(in_file).groups.items():
                row_numbers = sheet.loc[row_indexes, 'row_number'].tolist()
                for current in row_numbers:
                    others = ", ".join(str(n) for n in row_numbers if n != current)
                    add_error(current, _("Duplicate %s in file (also in row %s).") % (label, others))

            values = sheet.loc[filled, key].unique().tolist()
            if values:
                found = self.env[model_name].with_context(active_test=False).search_read(
                    [(field_name, 'in', values)], [field_name])
                existing = {str(r[field_name]).strip().casefold() for r in found}
                for row_number, value in zip(sheet['row_number'][filled], sheet[key][filled]):
                    if value.casefold() in existing:
                        add_error(row_number, _("%s '%s' already exists.") % (label, value))

        # departments: one query for all codes
        codes = sheet.loc[sheet['department_code'] != '', 'department_code'].unique().tolist()
        departments = {
            account.code: account.id
            for account in self.env['account.analytic.account'].search([
                ('code', 'in', codes), ('plan_id.segments', '=', 'segment1')])
        } if codes else {}

        # organizations the importing user may use (empty field = all organizations)
        allowed_orgs = self.env.user.allowed_segment1_ids
        allowed_org_ids = set()
        if allowed_orgs:
            allowed_org_ids = set(self.env['account.analytic.account'].search(
                [('id', 'child_of', allowed_orgs.ids)]).ids)

        # banks: one query per DISTINCT name (ilike keeps the old matching rule)
        Bank = self.env['res.bank']
        banks = {}
        for bank_name in sheet.loc[sheet['bank_name'] != '', 'bank_name'].unique():
            bank = Bank.search([('name', 'ilike', bank_name)], limit=1)
            if bank:
                banks[bank_name] = bank.id

        for row_number, code, bank_name in zip(
                sheet['row_number'], sheet['department_code'], sheet['bank_name']):
            if code:
                if code not in departments:
                    add_error(row_number, _("Department '%s' does not exist.") % code)
                elif allowed_org_ids and departments[code] not in allowed_org_ids:
                    add_error(row_number, _(
                        "Employee row not in allowed organization: department '%s'.") % code)
            # optional: a restricted user must also give a department
            # elif allowed_org_ids:
            #     add_error(row_number, _(
            #         "Employee row not in allowed organization: department is required."))

            if bank_name and bank_name not in banks:
                add_error(row_number, _("Bank '%s' does not exist.") % bank_name)

        return errors, departments, banks

    @staticmethod
    def _format_errors(errors):
        lines = [
            _("Row %s: %s") % (row_number, " | ".join(messages))
            for row_number, messages in sorted(errors.items())
        ]
        hidden = len(lines) - MAX_ERRORS_SHOWN
        lines = lines[:MAX_ERRORS_SHOWN]
        if hidden > 0:
            lines.append(_("... and %s more rows with errors.") % hidden)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Creation (bulk)
    # ------------------------------------------------------------------
    def _create_records(self, sheet, departments, banks):
        Job = self.env['hr.job']

        titles = sheet.loc[sheet['designation'] != '', 'designation'].unique().tolist()
        jobs = {job.name: job.id for job in Job.search([('name', 'in', titles)])}
        missing_titles = [title for title in titles if title not in jobs]
        if missing_titles:
            jobs.update({
                job.name: job.id
                for job in Job.create([{'name': title} for title in missing_titles])
            })

        records = sheet.to_dict('records')
        employees = self.env['hr.employee'].create([{
            'employee_no': row['employee_no'],
            'name': row['name'],
            'identification_id': row['national_id'],
            'segment1': departments.get(row['department_code'], False),
            # 'employee_type': row['employee_type'].lower(),
            'employee_type': _employee_type_key(row['employee_type']),
            'job_id': jobs.get(row['designation'], False),
            'bank_id': banks.get(row['bank_name'], False),
            'branch': row['branch'],
            'account_no': row['account_number'],
            'joining_date': _parse_date(row['joining_date_text']),
        } for row in records])

        currency_id = self.env.company.currency_id.id
        partner_bank_vals = [{
            'acc_number': row['account_number'],
            'bank_id': banks[row['bank_name']],
            'partner_id': employee.work_contact_id.id,
            'currency_id': currency_id,
            'allow_out_payment': True,
        } for employee, row in zip(employees, records)
            if row['account_number'] and row['bank_name'] in banks]
        if partner_bank_vals:
            self.env['res.partner.bank'].create(partner_bank_vals)

        return len(employees)

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------
    def action_import(self):
        self.ensure_one()
        if not self.file_data:
            raise ValidationError(_("Please upload a file."))

        sheet = self._read_sheet()
        if sheet.empty:
            raise UserError(_("The file contains no data rows."))

        errors, departments, banks = self._validate_sheet(sheet)
        if errors:
            raise UserError(
                _("Import blocked. No records were imported.\n"
                "Please correct all errors below and upload the file again.\n\n%s")
                % self._format_errors(errors))

        try:
            with self.env.cr.savepoint():
                imported_count = self._create_records(sheet, departments, banks)
        except Exception as error:
            raise UserError(
                _("Import failed and was fully rolled back. "
                "No records were imported.\n%s") % error)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Employee Import'),
                'message': _("%s employees imported successfully.") % imported_count,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    # def action_import(self):
    #     self.ensure_one()

    #     if not self.file_data:
    #         raise ValidationError(_("Please upload a file."))

    #     file_content = base64.b64decode(self.file_data)

    #     try:
    #         df = pd.read_excel(io.BytesIO(file_content))
    #         df.columns = df.columns.str.strip()
    #     except Exception as e:
    #         raise ValidationError(
    #             _("Unable to read file.\n%s") % str(e)
    #         )

    #     required_columns = [
    #         'Employee Name',
    #         'Employee ID',
    #         'National ID',
    #         'Department',
    #         'Designation',
    #         'Date of Joining',
    #         'Bank Name',
    #         'Branch',
    #         'Account Number',
    #     ]

    #     missing = [
    #         col for col in required_columns
    #         if col not in df.columns
    #     ]

    #     if missing:
    #         raise ValidationError(
    #             _("Missing columns:\n%s")
    #             % ", ".join(missing)
    #         )

    #     def _get_value(value):
    #         return '' if pd.isna(value) else str(value).strip()

    #     success = 0
    #     failed = 0
    #     errors = []

    #     for index, row in df.iterrows():

    #         row_no = index + 2

    #         try:

    #             employee_name = _get_value(row['Employee Name'])
    #             employee_no = _get_value(row['Employee ID'])
    #             national_id = _get_value(row['National ID'])
    #             department_code = _get_value(row['Department'])
    #             designation_name = _get_value(row['Designation'])
    #             bank_name = _get_value(row['Bank Name'])
    #             branch = _get_value(row['Branch'])
    #             account_no = _get_value(row['Account Number'])

    #             if not employee_name:
    #                 raise ValidationError(_("Employee Name is required."))

    #             if not employee_no:
    #                 raise ValidationError(_("Employee ID is required."))

    #             joining_date = False

    #             if pd.notna(row['Date of Joining']):

    #                 date_value = row['Date of Joining']

    #                 if isinstance(date_value, datetime):
    #                     joining_date = date_value.date()

    #                 else:

    #                     date_value = str(date_value).strip()

    #                     date_formats = [
    #                         '%d/%m/%Y',
    #                         '%d-%m-%Y',
    #                         '%d.%m.%Y',
    #                         '%Y-%m-%d',
    #                         '%d %m %Y',
    #                     ]

    #                     parsed = False

    #                     for fmt in date_formats:
    #                         try:
    #                             joining_date = datetime.strptime(
    #                                 date_value,
    #                                 fmt
    #                             ).date()

    #                             parsed = True
    #                             break

    #                         except ValueError:
    #                             continue

    #                     if not parsed:
    #                         raise ValidationError(
    #                             _("Invalid Date of Joining '%s'. "
    #                             "Use DD/MM/YYYY.")
    #                             % date_value
    #                         )

    #             # Employee Number Validation

    #             existing_employee = self.env[
    #                 'hr.employee'
    #             ].search(
    #                 [('employee_no', '=', employee_no)],
    #                 limit=1
    #             )

    #             if existing_employee:
    #                 raise ValidationError(
    #                     _("Employee Number already exists.")
    #                 )

    #             # National ID Validation

    #             if national_id:

    #                 existing_nic = self.env[
    #                     'hr.employee'
    #                 ].search(
    #                     [('identification_id', '=', national_id)],
    #                     limit=1
    #                 )

    #                 if existing_nic:
    #                     raise ValidationError(
    #                         _("National ID already exists.")
    #                     )

    #             # Department

    #             department = False

    #             if department_code:

    #                 department = self.env[
    #                     'account.analytic.account'
    #                 ].search([
    #                     ('code', '=', department_code),
    #                     ('plan_id.segments', '=', 'segment1')
    #                 ], limit=1)

    #                 if not department:
    #                     raise ValidationError(
    #                         _("Department '%s' does not exist.")
    #                         % department_code
    #                     )

    #             # Designation

    #             job = False

    #             if designation_name:

    #                 job = self.env[
    #                     'hr.job'
    #                 ].search(
    #                     [('name', '=', designation_name)],
    #                     limit=1
    #                 )

    #                 if not job:
    #                     job = self.env['hr.job'].create({
    #                         'name': designation_name,
    #                     })

    #             # Bank

    #             bank = False

    #             if bank_name:

    #                 bank = self.env[
    #                     'res.bank'
    #                 ].search(
    #                     [('name', 'ilike', bank_name)],
    #                     limit=1
    #                 )

    #                 if not bank:
    #                     raise ValidationError(
    #                         _("Bank '%s' does not exist.")
    #                         % bank_name
    #                     )
    #             if account_no:
    #                 existing_account = self.env['res.partner.bank'].search(
    #                     [('acc_number', '=', account_no)],
    #                     limit=1
    #                 )

    #                 if existing_account:
    #                     raise ValidationError(
    #                         _("Account Number '%s' already exists.")
    #                         % account_no
    #                     )

    #             vals = {
    #                 'employee_no': employee_no,
    #                 'name': employee_name,
    #                 'identification_id': national_id,
    #                 'segment1': department.id if department else False,
    #                 'job_id': job.id if job else False,
    #                 'bank_id': bank.id if bank else False,
    #                 'branch': branch,
    #                 'account_no': account_no,
    #                 'joining_date': joining_date,
    #             }

    #             employee = self.env['hr.employee'].create(vals)

    #             if bank and account_no:
    #                 self.env['res.partner.bank'].create({
    #                     'acc_number': account_no,
    #                     'bank_id': bank.id,
    #                     'partner_id': employee.work_contact_id.id,
    #                     'currency_id': self.env.company.currency_id.id,
    #                     'allow_out_payment': True,
    #                 })

    #             success += 1

    #         except Exception as e:

    #             failed += 1

    #             errors.append(
    #                 f"Row {row_no}: {str(e)}"
    #             )

    #     message = _(
    #         "Import Completed\n\n"
    #         "Total Records: %s\n"
    #         "Successful: %s\n"
    #         "Failed: %s"
    #     ) % (
    #         len(df),
    #         success,
    #         failed
    #     )

    #     if errors:
    #         message += "\n\nErrors:\n"
    #         message += "\n".join(errors[:20])

    #     return {
    #         'type': 'ir.actions.client',
    #         'tag': 'display_notification',
    #         'params': {
    #             'title': _('Employee Import'),
    #             'message': message,
    #             'sticky': True,
    #         }
    #     }

  