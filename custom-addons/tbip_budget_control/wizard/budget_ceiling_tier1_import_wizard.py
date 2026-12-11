from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import base64
import io


class BudgetCeilingTier1ImportWizard(models.TransientModel):
    _name = 'budget.ceiling.tier1.import.wizard'
    _description = 'Import Ceiling Tier1 Details from Excel'

    # =========================
    # FIELDS
    # =========================
    tier1_line_id = fields.Many2one('budget.ceiling.tier1.line', required=True)

    year_type = fields.Selection([
        ('current', 'Current FY'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
    ], required=True)

    detail_type = fields.Selection([
        ('general', 'General'),
        ('central', 'Central'),
        ('local', 'Local'),
    ], required=True)

    template = fields.Binary(required=True, string='Excel File')
    template_name = fields.Char()

    error_count = fields.Integer(readonly=True)
    error_file = fields.Binary(readonly=True)
    error_file_name = fields.Char(readonly=True)

    state = fields.Selection([
        ('upload', 'Upload'),
        ('error', 'Errors Found'),
    ], default='upload')

    tier1_display_name = fields.Char(string="Tier 1 Ceiling", readonly=True)

    # =========================
    # DEFAULTS
    # =========================
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        ctx = self.env.context
        line_id = ctx.get('default_tier1_line_id')

        if line_id:
            line = self.env['budget.ceiling.tier1.line'].browse(line_id)
            res['tier1_display_name'] = line.tier1_id.display_name

        res['year_type'] = ctx.get('default_year_type')
        res['detail_type'] = ctx.get('default_detail_type')

        return res

    # =========================
    # HELPERS
    # =========================
    def _get_record_name(self):
        return (
                self.tier1_line_id.tier1_id.display_name
                or self.tier1_line_id.display_name
                or ''
        )

    def _get_safe_name(self):
        return self._get_record_name().replace('/', '_')

    def _compute_expected_year(self):
        fy = self.tier1_line_id.tier1_id.fiscal_year_id

        base_year = None
        if fy:
            base_year = fy.date_from.year if fy.date_from else (
                fy.date_to.year if fy.date_to else None
            )

        if not base_year:
            return None

        if self.year_type == 'current':
            return base_year
        elif self.year_type == 'plus_1':
            return base_year + 1
        elif self.year_type == 'plus_2':
            return base_year + 2

        return base_year

    # =========================
    # TEMPLATE VALIDATION
    # =========================
    def _find_template_info(self, ws):
        for row in ws.iter_rows(min_row=1, max_row=100, values_only=True):
            for cell in row:
                if cell and isinstance(cell, str) and 'data:' in cell.lower():
                    return cell.lower()
        return ''

    def _extract_template_meta(self, text):
        parts = [p.strip() for p in text.replace('data:', '').split('|')]

        year_type = parts[1] if len(parts) > 1 else ''
        detail_type = parts[2] if len(parts) > 2 else ''

        fy = ''
        if len(parts) > 3 and 'fy' in parts[3]:
            fy = parts[3].split(':')[-1].strip()

        return year_type, detail_type, fy

    def _validate_template(self, ws):
        info = self._find_template_info(ws)

        if not info:
            raise ValidationError(_("Invalid template: Missing metadata (Data: ...)"))

        tmpl_year, tmpl_detail, tmpl_fy = self._extract_template_meta(info)

        year_map = {
            'current': 'current',
            'fy+1': 'plus_1',
            'plus_1': 'plus_1',
            'fy+2': 'plus_2',
            'plus_2': 'plus_2',
        }

        year_labels = {
            'current': 'Current FY',
            'plus_1': 'FY+1',
            'plus_2': 'FY+2',
        }

        mapped_year = year_map.get(tmpl_year.strip().lower())
        mapped_detail = tmpl_detail.strip().lower()

        expected_year = self._compute_expected_year()

        target_year_label = year_labels.get(self.year_type, self.year_type)
        target_detail_label = self.detail_type.capitalize()

        if mapped_year != self.year_type or mapped_detail != self.detail_type:
            raise ValidationError(_(
                "Wrong template uploaded.\n\n"
                "The file you uploaded is a '%s / %s / FY: %s' template.\n"
                "This import expects a '%s / %s / FY: %s' template.\n\n"
                "To fix this:\n"
                "1. Close this dialog.\n"
                "2. Click 'Export Template' from the %s view.\n"
                "3. Fill in the exported file and import it here."
            ) % (
                tmpl_year.capitalize(),
                tmpl_detail.capitalize(),
                tmpl_fy or '-',
                target_year_label,
                target_detail_label,
                expected_year or '-',
                target_detail_label,
            ))

        if tmpl_fy and expected_year and str(tmpl_fy) != str(expected_year):
            raise ValidationError(_(
                "Wrong template uploaded.\n\n"
                "The file is for FY: %s but this import is for FY: %s.\n\n"
                "Please export a fresh template for FY: %s and try again."
            ) % (
                tmpl_fy,
                expected_year,
                expected_year,
            ))

    # =========================
    # IMPORT
    # =========================
    def action_import(self):
        self.ensure_one()

        if not self.template:
            raise UserError(_("Please upload an Excel file before importing."))

        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(base64.b64decode(self.template)), data_only=True)
        ws = wb.active

        self._validate_template(ws)

        header = [str(c.value).strip().lower() if c.value else '' for c in ws[1]]

        org_idx = next((i for i, h in enumerate(header) if h == 'org code'), None)
        amt_idx = next((i for i, h in enumerate(header) if 'proposed amount' in h), None)

        if org_idx is None or amt_idx is None:
            raise ValidationError(_("Missing required columns."))

        Detail = self.env['budget.ceiling.tier1.detail']
        errors = []

        # =========================
        # VALIDATION LOOP
        # =========================
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                break

            org = str(row[org_idx] or '').strip()
            if not org:
                continue

            segment = self.env['account.analytic.account'].search(
                [('code', '=', org)], limit=1
            )

            if not segment:
                errors.append({
                    'row': row_idx,
                    'org_code': org,
                    'description': '',
                    'column': 'Org Code',
                    'value': org,
                    'error': 'Organization not found',
                })
                continue

            try:
                float(row[amt_idx] or 0)
            except Exception:
                errors.append({
                    'row': row_idx,
                    'org_code': org,
                    'description': segment.name,
                    'column': 'Proposed Amount',
                    'value': row[amt_idx],
                    'error': 'Invalid value (expected a number)',
                })

        # =========================
        # HANDLE ERRORS
        # =========================
        if errors:
            file_data = self._generate_error_report(errors)

            self.write({
                'error_count': len(errors),
                'error_file': file_data,
                'error_file_name': f'import_errors_{self._get_safe_name()}.xlsx',
                'state': 'error',
            })

            return {
                'type': 'ir.actions.act_window',
                'res_model': self._name,
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        # =========================
        # IMPORT DATA (🔥 THIS WAS MISSING)
        # =========================
        updated = 0
        created = 0

        for row in ws.iter_rows(min_row=2, values_only=True):
            if not any(row):
                break

            org = str(row[org_idx] or '').strip()
            if not org:
                continue

            amount = float(row[amt_idx] or 0)

            segment = self.env['account.analytic.account'].search(
                [('code', '=', org)], limit=1
            )

            if not segment:
                continue

            rec = Detail.search([
                ('tier1_line_id', '=', self.tier1_line_id.id),
                ('segment1', '=', segment.id),
                ('year_type', '=', self.year_type),
                ('detail_type', '=', self.detail_type),
            ], limit=1)

            if rec:
                rec.planned_amount = amount
                updated += 1
            else:
                Detail.create({
                    'tier1_line_id': self.tier1_line_id.id,
                    'segment1': segment.id,
                    'year_type': self.year_type,
                    'detail_type': self.detail_type,
                    'planned_amount': amount,
                })
                created += 1

        # =========================
        # SUCCESS MESSAGE (FIXED)
        # =========================
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Complete — %s') % self._get_record_name(),
                'message': _('%s updated, %s created.') % (updated, created),
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    # =========================
    # ERROR REPORT (FIXED + AUTO WIDTH)
    # =========================
    def _generate_error_report(self, errors):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        ws = wb.active

        title_fill = PatternFill(start_color="C00000", fill_type="solid")
        header_fill = PatternFill(start_color="4472C4", fill_type="solid")
        highlight = PatternFill(start_color="FFF2CC", fill_type="solid")

        center = Alignment(horizontal="center")

        ws.merge_cells('A1:G1')
        ws['A1'] = f"Import Validation Errors — {self._get_record_name()}"
        ws['A1'].fill = title_fill
        ws['A1'].font = Font(color="FFFFFF", bold=True)
        ws['A1'].alignment = center

        ws['A3'] = "Total Errors:"
        ws['B3'] = len(errors)

        headers = ['#', 'Code', 'Description', 'Row', 'Column', 'Invalid Value', 'Error']

        for i, h in enumerate(headers, 1):
            cell = ws.cell(5, i, h)
            cell.fill = header_fill
            cell.font = Font(color="FFFFFF", bold=True)

        for i, e in enumerate(errors, 1):
            r = 5 + i
            ws.cell(r, 1, i)
            ws.cell(r, 2, e['org_code'])
            ws.cell(r, 3, e['description'])
            ws.cell(r, 4, e['row'])
            ws.cell(r, 5, e['column'])

            c = ws.cell(r, 6, e['value'])
            c.fill = highlight

            ws.cell(r, 7, e['error'])

        # AUTO WIDTH
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)

            for cell in col:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))

            ws.column_dimensions[col_letter].width = min(max_len + 4, 50)

        buf = io.BytesIO()
        wb.save(buf)

        return base64.b64encode(buf.getvalue())

    # =========================
    # BACK
    # =========================
    def action_back_to_upload(self):
        self.write({
            'state': 'upload',
            'error_count': 0,
            'error_file': False,
            'template': False,
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
