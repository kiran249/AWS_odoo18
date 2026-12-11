import base64
import io

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
except ImportError:
    openpyxl = None


class BudgetPlanningImportWizard(models.TransientModel):
    _name = 'budget.planning.import.wizard'
    _description = 'Import Budget Planning Lines from Excel'

    planning_id = fields.Many2one(
        comodel_name='budget.planning',
        string='Budget Planning',
        required=True,
    )
    file = fields.Binary(string='Excel File', required=True)
    file_name = fields.Char(string='File Name')
    error_count = fields.Integer(
        string='Error Count',
        readonly=True,
    )
    error_file = fields.Binary(
        string='Error Report',
        readonly=True,
    )
    error_file_name = fields.Char(
        string='Error Report Filename',
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ('upload', 'Upload'),
            ('error', 'Errors Found'),
        ],
        default='upload',
    )

    is_dmfas = fields.Boolean(
        string='DMFAS Import',
        default=lambda self: self.env.context.get('default_is_dmfas', False),
    )

    def action_import(self):
        self.ensure_one()
        if not openpyxl:
            raise UserError(
                _('openpyxl library is required. '
                  'Install it with: pip install openpyxl')
            )
        if not self.file:
            raise UserError(_('Please upload an Excel file.'))

        planning = self.planning_id
        lines = planning.planning_line_ids
        if not lines:
            raise UserError(_('No planning lines found on this budget planning.'))

        # Determine fiscal year for label matching
        fy = planning.fiscal_year_id
        year = None
        if fy:
            if fy.date_from:
                year = fy.date_from.year
            elif fy.date_to:
                year = fy.date_to.year

        # All five amount columns are editable
        editable_fields = ['amt_minus_2', 'amt_minus_1', 'amt_current', 'amt_plus_1', 'amt_plus_2']
        editable_labels = [
            f"{year - 2} Actual"    if year else "FY-2 Actual",
            f"{year - 1} Approved"  if year else "FY-1 Approved",
            f"{year} Planned"       if year else "FY Planned",
            f"{year + 1} Projected" if year else "FY+1 Projected",
            f"{year + 2} Projected" if year else "FY+2 Projected",
        ]

        # Build lookup: (budget_type, account code) -> line record
        # Parent lines (those referenced as parent_line_id) are read-only
        parent_ids = set(
            lines.filtered(lambda l: l.parent_line_id)
                 .mapped('parent_line_id').ids
        )
        key_to_line = {}
        for line in lines:
            account = line.with_context(show_parent_account=True).sudo().account_id
            if account and account.code:
                bt = (line.budget_type_id.name or '').strip()
                key_to_line[(bt, str(account.code).strip())] = line

        # Parse Excel
        file_data = base64.b64decode(self.file)
        wb = openpyxl.load_workbook(io.BytesIO(file_data), data_only=True)
        ws = wb.active

        header = [str(cell.value).strip() if cell.value is not None else ''
                  for cell in ws[1]]

        if len(header) < 4:
            raise UserError(
                _('Invalid file format. Expected at least: '
                  'Budget Type, Group, Sub Group, Account Code, Account Name.')
            )

        # Locate budget-type, account-code, source-of-fund (code & name)
        # and editable amount columns by header label
        col_budget_type_idx = None
        col_acc_code_idx = None
        col_sof_code_idx = None
        col_sof_name_idx = None
        editable_col_indices = {}   # label -> 0-based index in header

        for idx, h in enumerate(header):
            if h == 'Budget Type':
                col_budget_type_idx = idx
            if h == 'Account Code':
                col_acc_code_idx = idx
            if h == 'Source of Fund Code':
                col_sof_code_idx = idx
            if h == 'Source of Fund Name':
                col_sof_name_idx = idx
            if h in editable_labels:
                editable_col_indices[h] = idx

        if col_acc_code_idx is None:
            raise UserError(
                _('Could not find "Account Code" column in the uploaded file. '
                  'Please use the template downloaded from this record.')
            )

        if not editable_col_indices:
            raise UserError(
                _('Could not find any editable amount columns in the uploaded file.')
            )

        # Map label -> field name
        label_to_field = dict(zip(editable_labels, editable_fields))

        # Source of Fund resolver (code preferred, falls back to name)
        AnalyticAccount = self.env['account.analytic.account'].sudo()
        sof_cache = {}  # (code, name) -> analytic account record or False

        def resolve_sof(sof_code, sof_name):
            key = (sof_code, sof_name)
            if key in sof_cache:
                return sof_cache[key]
            sof = False
            if sof_code:
                sof = AnalyticAccount.search([('code', '=', sof_code)], limit=1)
            if not sof and sof_name:
                sof = AnalyticAccount.search([('name', '=', sof_name)], limit=1)
            sof_cache[key] = sof
            return sof

        # ── PASS 1: Validate ────────────────────────────────────────────────
        errors = []
        for row_idx in range(2, ws.max_row + 1):
            row_cells = [cell.value for cell in ws[row_idx]]

            # Stop at blank rows (instruction block starts here)
            if not any(row_cells):
                break

            if col_acc_code_idx >= len(row_cells):
                continue
            code = str(row_cells[col_acc_code_idx] or '').strip()
            if not code:
                continue

            bt = ''
            if col_budget_type_idx is not None and col_budget_type_idx < len(row_cells):
                bt = str(row_cells[col_budget_type_idx] or '').strip()

            line = key_to_line.get((bt, code))
            if not line:
                # Unknown code — warn but don't block
                errors.append({
                    'excel_row': row_idx,
                    'code': code,
                    'description': '',
                    'column': '',
                    'value': '',
                    'error': f'Account code "{code}" (Budget Type "{bt}") not found in planning lines — skipped.',
                })
                continue

            if line.id in parent_ids:
                continue  # silently skip parent/computed rows

            # DMFAS template may only touch debt receipt / debt payment rows
            if self.is_dmfas and not line.budget_type_id.include_in_debt_template:
                errors.append({
                    'excel_row': row_idx,
                    'code': code,
                    'description': line.account_sub_chapter_id.name or '',
                    'column': '',
                    'value': '',
                    'error': 'Non-debt row is not allowed in the DMFAS template — skipped.',
                })
                continue

            account = line.with_context(show_parent_account=True).sudo().account_id
            account_name = account.name if account else code

            # Validate Source of Fund if any value supplied
            sof_code = ''
            if col_sof_code_idx is not None and col_sof_code_idx < len(row_cells):
                sof_code = str(row_cells[col_sof_code_idx] or '').strip()

            sof_name = ''
            if col_sof_name_idx is not None and col_sof_name_idx < len(row_cells):
                sof_name = str(row_cells[col_sof_name_idx] or '').strip()

            if (sof_code or sof_name) and not resolve_sof(sof_code, sof_name):
                errors.append({
                    'excel_row': row_idx,
                    'code': code,
                    'description': account_name,
                    'column': 'Source of Fund',
                    'value': sof_code or sof_name,
                    'error': f'Source of Fund "{sof_code or sof_name}" not found.',
                })

            # Validate amount columns are numeric
            for label, col_idx in editable_col_indices.items():
                if col_idx >= len(row_cells):
                    continue
                val = row_cells[col_idx]
                if val is None or val == '':
                    continue
                try:
                    float(val)
                except (ValueError, TypeError):
                    errors.append({
                        'excel_row': row_idx,
                        'code': code,
                        'description': account_name,
                        'column': label,
                        'value': str(val),
                        'error': 'Invalid value (expected a number)',
                    })

        if errors:
            error_file_data = self._generate_error_report(errors, planning)
            error_filename = f"import_errors_{planning.name}.xlsx"
            self.write({
                'error_count': len(errors),
                'error_file': error_file_data,
                'error_file_name': error_filename,
                'state': 'error',
            })
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'budget.planning.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        # ── PASS 2: Import ──────────────────────────────────────────────────
        imported_count = 0
        for row_idx in range(2, ws.max_row + 1):
            row_cells = [cell.value for cell in ws[row_idx]]

            if not any(row_cells):
                break

            if col_acc_code_idx >= len(row_cells):
                continue
            code = str(row_cells[col_acc_code_idx] or '').strip()
            if not code:
                continue

            bt = ''
            if col_budget_type_idx is not None and col_budget_type_idx < len(row_cells):
                bt = str(row_cells[col_budget_type_idx] or '').strip()

            line = key_to_line.get((bt, code))
            if not line or line.id in parent_ids:
                continue

            # DMFAS template may only modify debt rows; silently skip others
            if self.is_dmfas and not line.budget_type_id.include_in_debt_template:
                continue

            write_vals = {}
            for label, col_idx in editable_col_indices.items():
                field_name = label_to_field[label]
                val = row_cells[col_idx] if col_idx < len(row_cells) else None
                try:
                    write_vals[field_name] = float(val or 0)
                except (ValueError, TypeError):
                    write_vals[field_name] = 0.0
                imported_count += 1

            # Source of Fund (segment2) — resolve by code, fall back to name
            sof_code = ''
            if col_sof_code_idx is not None and col_sof_code_idx < len(row_cells):
                sof_code = str(row_cells[col_sof_code_idx] or '').strip()

            sof_name = ''
            if col_sof_name_idx is not None and col_sof_name_idx < len(row_cells):
                sof_name = str(row_cells[col_sof_name_idx] or '').strip()

            if sof_code or sof_name:
                sof = resolve_sof(sof_code, sof_name)
                if sof:
                    write_vals['segment2'] = sof.id

            if write_vals:
                line.write(write_vals)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Successful'),
                'message': _(
                    '%d cell values imported successfully.',
                    imported_count
                ),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def _generate_error_report(self, errors, planning):
        """Generate a formatted Excel file listing all validation errors."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Validation Errors'

        # Styles
        title_font = Font(bold=True, size=14, color='FFFFFF')
        title_fill = PatternFill(
            start_color='C00000', end_color='C00000', fill_type='solid',
        )
        header_font = Font(bold=True, size=11, color='FFFFFF')
        header_fill = PatternFill(
            start_color='4472C4', end_color='4472C4', fill_type='solid',
        )
        summary_font = Font(bold=True, size=11)
        error_fill = PatternFill(
            start_color='FFF2CC', end_color='FFF2CC', fill_type='solid',
        )
        alt_fill = PatternFill(
            start_color='F2F2F2', end_color='F2F2F2', fill_type='solid',
        )
        thin_border = Border(
            left=Side(style='thin', color='D0D0D0'),
            right=Side(style='thin', color='D0D0D0'),
            top=Side(style='thin', color='D0D0D0'),
            bottom=Side(style='thin', color='D0D0D0'),
        )

        # Title row
        ws.merge_cells('A1:G1')
        title_cell = ws['A1']
        title_cell.value = f'Import Validation Errors — {planning.name}'
        title_cell.font = title_font
        title_cell.fill = title_fill
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[1].height = 30

        # Summary row
        ws['A3'] = 'Total Errors:'
        ws['A3'].font = summary_font
        ws['B3'] = len(errors)
        ws['B3'].font = Font(bold=True, size=11, color='C00000')

        # Header row
        headers = [
            '#', 'Code', 'Description', 'Row', 'Column', 'Invalid Value', 'Error'
        ]
        for col_idx, h in enumerate(headers, 1):
            cell = ws.cell(row=5, column=col_idx, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')
            cell.border = thin_border

        # Error rows
        for i, err in enumerate(errors):
            row_num = 6 + i
            ws.cell(row=row_num, column=1, value=i + 1).border = thin_border
            ws.cell(row=row_num, column=2, value=err['code']).border = thin_border
            ws.cell(row=row_num, column=3, value=err['description']).border = thin_border
            ws.cell(row=row_num, column=4, value=err['excel_row']).border = thin_border
            ws.cell(row=row_num, column=5, value=err['column']).border = thin_border

            val_cell = ws.cell(row=row_num, column=6, value=err['value'])
            val_cell.fill = error_fill
            val_cell.border = thin_border

            ws.cell(row=row_num, column=7, value=err['error']).border = thin_border

            # Alternate row shading
            if i % 2 == 1:
                for c in range(1, 8):
                    cell = ws.cell(row=row_num, column=c)
                    if c != 6:
                        cell.fill = alt_fill

        # Column widths
        ws.column_dimensions['A'].width = 6
        ws.column_dimensions['B'].width = 15
        ws.column_dimensions['C'].width = 30
        ws.column_dimensions['D'].width = 12
        ws.column_dimensions['E'].width = 25
        ws.column_dimensions['F'].width = 20
        ws.column_dimensions['G'].width = 45

        # Auto-filter on header row
        ws.auto_filter.ref = f'A5:G{5 + len(errors)}'

        # Freeze panes below header
        ws.freeze_panes = 'A6'

        output = io.BytesIO()
        wb.save(output)
        return base64.b64encode(output.getvalue())

    def action_back_to_upload(self):
        self.write({
            'error_count': 0,
            'error_file': False,
            'error_file_name': False,
            'state': 'upload',
            'file': False,
            'file_name': False,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'budget.planning.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }