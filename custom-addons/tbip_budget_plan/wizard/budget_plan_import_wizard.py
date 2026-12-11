import base64
import io
import json

from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
except ImportError:
    openpyxl = None


class BudgetPlanImportWizard(models.TransientModel):
    _name = 'budget.plan.import.wizard'
    _description = 'Import Budget Plan from Excel'

    plan_id = fields.Many2one(
        comodel_name='budget.plan',
        string='Budget Plan',
        required=True,
    )
    file = fields.Binary(
        string='Excel File',
        required=True,
    )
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

    def action_import(self):
        self.ensure_one()
        if not openpyxl:
            raise UserError(
                _('openpyxl library is required. '
                  'Install it with: pip install openpyxl')
            )
        if not self.file:
            raise UserError(_('Please upload an Excel file.'))

        plan = self.plan_id
        if not plan.budget_plan_type_id:
            raise UserError(
                _('Budget Plan has no Budget Type configured.')
            )

        matrix_data = plan.matrix_data
        if not matrix_data or not matrix_data.get('rows'):
            raise UserError(
                _('Please generate the matrix first before importing.')
            )

        # Parse Excel
        file_data = base64.b64decode(self.file)
        wb = openpyxl.load_workbook(
            io.BytesIO(file_data), data_only=True
        )
        ws = wb.active

        header = [cell.value for cell in ws[1]]
        if len(header) < 3:
            raise UserError(
                _('Invalid file format. Expected at least: '
                  'Code, Description, and one column.')
            )

        # Map columns by position
        matrix_columns = matrix_data.get('columns', [])
        excel_col_ids = []
        col_headers = []
        for idx in range(2, len(header)):
            col_pos = idx - 2
            if col_pos < len(matrix_columns):
                excel_col_ids.append(str(matrix_columns[col_pos]['id']))
                col_headers.append(str(header[idx] or f'Column {col_pos + 1}'))
            else:
                excel_col_ids.append(None)
                col_headers.append(str(header[idx] or ''))

        # Map row codes to row IDs
        row_code_to_id = {}
        row_computed = set()
        for row_def in matrix_data.get('rows', []):
            code = str(row_def.get('code', '')).strip()
            if code:
                row_code_to_id[code] = str(row_def['id'])
            if row_def.get('is_computed') or row_def.get('formula'):
                row_computed.add(str(row_def['id']))

        # --- PASS 1: Validate all cells ---
        errors = []
        for row_idx in range(2, ws.max_row + 1):
            row_cells = [cell.value for cell in ws[row_idx]]
            if not row_cells or not row_cells[0]:
                continue

            code = str(row_cells[0]).strip()
            row_id = row_code_to_id.get(code)
            if not row_id or row_id in row_computed:
                continue

            row_desc = str(row_cells[1] or code).strip()

            for col_offset, col_id in enumerate(excel_col_ids):
                if not col_id:
                    continue
                cell_idx = 2 + col_offset
                if cell_idx >= len(row_cells):
                    continue
                val = row_cells[cell_idx]
                if val is None or val == '' or val == 0:
                    continue
                try:
                    float(val)
                except (ValueError, TypeError):
                    col_name = (
                        col_headers[col_offset]
                        if col_offset < len(col_headers)
                        else f'Col {col_offset + 1}'
                    )
                    errors.append({
                        'excel_row': row_idx,
                        'code': code,
                        'description': row_desc,
                        'column': col_name,
                        'value': str(val),
                        'error': 'Invalid value (expected a number)',
                    })

        # If errors found, generate error report Excel and let user download
        if errors:
            error_file_data = self._generate_error_report(errors, plan)
            error_filename = f"import_errors_{plan.name}.xlsx"
            self.write({
                'error_count': len(errors),
                'error_file': error_file_data,
                'error_file_name': error_filename,
                'state': 'error',
            })
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'budget.plan.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        # --- PASS 2: Import valid data ---
        new_values = json.loads(json.dumps(
            matrix_data.get('values', {})
        ))
        imported_count = 0

        for row_idx in range(2, ws.max_row + 1):
            row_cells = [cell.value for cell in ws[row_idx]]
            if not row_cells or not row_cells[0]:
                continue

            code = str(row_cells[0]).strip()
            row_id = row_code_to_id.get(code)
            if not row_id or row_id in row_computed:
                continue

            if row_id not in new_values:
                new_values[row_id] = {}

            for col_offset, col_id in enumerate(excel_col_ids):
                if not col_id:
                    continue
                cell_idx = 2 + col_offset
                if cell_idx < len(row_cells):
                    val = row_cells[cell_idx]
                    try:
                        val = float(val or 0)
                    except (ValueError, TypeError):
                        val = 0.0
                else:
                    val = 0.0
                new_values[row_id][col_id] = val
                imported_count += 1

        # Recompute totals
        self._recompute_totals(
            new_values,
            matrix_data.get('rows', []),
            matrix_data.get('columns', []),
        )

        # Save
        plan.write({
            'matrix_data': {
                **matrix_data,
                'values': new_values,
            }
        })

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
                'next': {
                    'type': 'ir.actions.act_window_close',
                },
            },
        }

    def _generate_error_report(self, errors, plan):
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
        thin_border = Border(
            left=Side(style='thin', color='D0D0D0'),
            right=Side(style='thin', color='D0D0D0'),
            top=Side(style='thin', color='D0D0D0'),
            bottom=Side(style='thin', color='D0D0D0'),
        )

        # Title row
        ws.merge_cells('A1:F1')
        title_cell = ws['A1']
        title_cell.value = f'Import Validation Errors — {plan.name}'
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
            '#', 'Code', 'Description', 'Excel Row', 'Column', 'Invalid Value', 'Error'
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
                alt_fill = PatternFill(
                    start_color='F2F2F2', end_color='F2F2F2', fill_type='solid',
                )
                for c in range(1, 8):
                    cell = ws.cell(row=row_num, column=c)
                    if c != 6:
                        cell.fill = alt_fill

        # Column widths
        ws.column_dimensions['A'].width = 6
        ws.column_dimensions['B'].width = 12
        ws.column_dimensions['C'].width = 30
        ws.column_dimensions['D'].width = 12
        ws.column_dimensions['E'].width = 25
        ws.column_dimensions['F'].width = 20
        ws.column_dimensions['G'].width = 35

        # Auto-filter on header
        ws.auto_filter.ref = f'A5:G{5 + len(errors)}'

        # Freeze panes below header
        ws.freeze_panes = 'A6'

        output = io.BytesIO()
        wb.save(output)
        return base64.b64encode(output.getvalue())

    def action_back_to_upload(self):
        """Go back to upload state to re-upload file."""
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
            'res_model': 'budget.plan.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _recompute_totals(self, values, rows, columns):
        """Recompute computed rows in the values dict."""
        computed = [
            r for r in rows
            if r.get('is_computed') and r.get('children')
        ]
        computed.sort(key=lambda r: r.get('level', 0), reverse=True)

        for row in computed:
            rk = str(row['id'])
            if rk not in values:
                values[rk] = {}
            for col in columns:
                ck = str(col['id'])
                total = 0.0
                for child_id in row.get('children', []):
                    crv = values.get(str(child_id), {})
                    total += crv.get(ck, 0.0)
                values[rk][ck] = total
