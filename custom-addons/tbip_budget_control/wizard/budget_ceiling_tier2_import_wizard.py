from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import base64
import io


class BudgetCeilingTier2ImportWizard(models.TransientModel):
    _name = 'budget.ceiling.tier2.import.wizard'
    _description = 'Import Ceiling Tier2 Details from Excel'

    # =========================
    # FIELDS
    # =========================
    tier2_line_id = fields.Many2one(
        'budget.ceiling.tier2.line',
        required=True,
    )

    year_type = fields.Selection([
        ('current', 'Current FY'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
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

    tier2_display_name = fields.Char(string="Tier 2 Ceiling", readonly=True)

    # =========================
    # DEFAULTS
    # =========================
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        ctx = self.env.context
        line_id = ctx.get('default_tier2_line_id')

        if line_id:
            line = self.env['budget.ceiling.tier2.line'].browse(line_id)
            res['tier2_display_name'] = line.tier2_id.display_name

        if ctx.get('default_year_type'):
            res['year_type'] = ctx.get('default_year_type')

        return res

    # =========================
    # HELPERS
    # =========================
    def _get_record_name(self):
        return (
            self.tier2_line_id.tier2_id.display_name
            or self.tier2_line_id.display_name
            or ''
        )

    def _get_safe_name(self):
        return self._get_record_name().replace('/', '_')

    def _compute_expected_year(self):
        fy = self.tier2_line_id.tier2_id.fiscal_year_id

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
    # ALLOWED-DOMAIN HELPER
    # =========================
    def _get_allowed_analytic_ids_for_segment(self, seg_field):
        """
        Return a set of analytic.account IDs the current user is allowed to
        pick for the given segment field (e.g. 'segment1', 'segment3', ...).

        Mirrors the per-user "Allowed Organization / Program / Geo-Location /
        Source of Fund / Project" restriction shown on the user form.

        - If the user has explicit allowed values: return the child_of those
          values (block_entries=False) — this respects hierarchical analytic
          accounts the same way the planning wizard does.
        - If the user has no restriction set: return None to signal
          "no restriction — anything goes".
        """
        user = self.env.user
        allowed_field = f'allowed_{seg_field}_ids'

        # User may not have the field at all (e.g. older module versions) —
        # in that case treat it as "no restriction".
        if not hasattr(user, allowed_field):
            return None

        allowed_values = getattr(user, allowed_field)
        if not allowed_values:
            # No restriction configured for this user → allow everything
            return None

        allowed_records = self.env['account.analytic.account'].search([
            ('id', 'child_of', allowed_values.ids),
            ('block_entries', '=', False),
        ])
        return set(allowed_records.ids)

    # =========================
    # TEMPLATE VALIDATION
    # =========================
    def _find_template_info(self, ws):
        """Locate the 'Data: ...' metadata line written by the exporter."""
        for row in ws.iter_rows(min_row=1, max_row=100, values_only=True):
            for cell in row:
                if cell and isinstance(cell, str) and 'data:' in cell.lower():
                    return cell.lower()
        return ''

    def _extract_template_meta(self, text):
        """
        Tier2 export writes:
            'Data: <ceiling_type> | <year_type> | FY: <year>'

        Returns (year_type, fy).
        """
        parts = [p.strip() for p in text.replace('data:', '').split('|')]

        year_type = parts[1] if len(parts) > 1 else ''

        fy = ''
        if len(parts) > 2 and 'fy' in parts[2]:
            fy = parts[2].split(':')[-1].strip()

        return year_type, fy

    def _validate_template(self, ws):
        info = self._find_template_info(ws)

        if not info:
            raise ValidationError(_("Invalid template: Missing metadata (Data: ...)"))

        tmpl_year, tmpl_fy = self._extract_template_meta(info)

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
        expected_year = self._compute_expected_year()
        target_year_label = year_labels.get(self.year_type, self.year_type)

        if mapped_year != self.year_type:
            raise ValidationError(_(
                "Wrong template uploaded.\n\n"
                "The file you uploaded is a '%s / FY: %s' template.\n"
                "This import expects a '%s / FY: %s' template.\n\n"
                "To fix this:\n"
                "1. Close this dialog.\n"
                "2. Click 'Export Template' from the correct view.\n"
                "3. Fill in the exported file and import it here."
            ) % (
                tmpl_year.capitalize() or '-',
                tmpl_fy or '-',
                target_year_label,
                expected_year or '-',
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

    def action_import(self):
        self.ensure_one()

        if not self.template:
            raise UserError(_("Please upload an Excel file before importing."))

        from openpyxl import load_workbook

        try:
            wb = load_workbook(
                io.BytesIO(base64.b64decode(self.template)),
                data_only=True,
            )
        except Exception as e:
            raise UserError(_("Could not read the Excel file: %s") % str(e))

        ws = wb.active

        self._validate_template(ws)

        # =========================
        # READ HEADER
        # =========================
        header = [
            str(c.value).strip().lower() if c.value else ''
            for c in ws[1]
        ]

        org_idx = next((
            i for i, h in enumerate(header)
            if h == 'org code'
        ), None)

        program_idx = next((
            i for i, h in enumerate(header)
            if h == 'program'
        ), None)

        geo_idx = next((
            i for i, h in enumerate(header)
            if h == 'geo-location'
        ), None)

        sof_idx = next((
            i for i, h in enumerate(header)
            if h == 'source of fund'
        ), None)

        project_idx = next((
            i for i, h in enumerate(header)
            if h == 'project'
        ), None)

        amt_idx = next((
            i for i, h in enumerate(header)
            if 'proposed amount' in h
        ), None)

        Analytic = self.env['account.analytic.account']
        Organization = self.env['budget.ceiling.tier2.organization']

        # =========================
        # PRE-CACHE ALLOWED IDS PER SEGMENT (one search per segment, not per row)
        # None = no restriction configured → allow anything
        # set() = explicit empty (would block everything — unlikely in practice)
        # =========================
        allowed_ids_map = {
            'segment1': self._get_allowed_analytic_ids_for_segment('segment1'),
            'segment3': self._get_allowed_analytic_ids_for_segment('segment3'),
            'segment4': self._get_allowed_analytic_ids_for_segment('segment4'),
            'segment5': self._get_allowed_analytic_ids_for_segment('segment5'),
            'segment6': self._get_allowed_analytic_ids_for_segment('segment6'),
        }

        errors = []
        updated = 0

        # =========================
        # IMPORT
        # =========================
        for row_idx, row in enumerate(
                ws.iter_rows(min_row=2, values_only=True),
                start=2
        ):

            if not any(row):
                break

            org_code = str(row[org_idx] or '').strip() if org_idx is not None else ''
            program_code = str(row[program_idx] or '').strip() if program_idx is not None else ''
            geo_code = str(row[geo_idx] or '').strip() if geo_idx is not None else ''
            sof_code = str(row[sof_idx] or '').strip() if sof_idx is not None else ''
            project_code = str(row[project_idx] or '').strip() if project_idx is not None else ''

            amount = row[amt_idx] if amt_idx is not None else 0

            if not org_code:
                continue

            # =========================
            # FIND EXISTING SEGMENTS
            # =========================
            segment1 = Analytic.search([
                ('code', '=', org_code),
                ('block_entries', '=', False),
            ], limit=1)

            segment3 = False
            if program_code:
                segment3 = Analytic.search([
                    ('code', '=', program_code),
                    ('block_entries', '=', False),
                ], limit=1)

            segment4 = False
            if geo_code:
                segment4 = Analytic.search([
                    ('code', '=', geo_code),
                    ('block_entries', '=', False),
                ], limit=1)

            segment5 = False
            if sof_code:
                segment5 = Analytic.search([
                    ('code', '=', sof_code),
                    ('block_entries', '=', False),
                ], limit=1)

            segment6 = False
            if project_code:
                segment6 = Analytic.search([
                    ('code', '=', project_code),
                    ('block_entries', '=', False),
                ], limit=1)

            # =========================
            # VALIDATE EXISTING DATA
            # =========================
            if not segment1:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': '',
                    'column': 'Org Code',
                    'value': org_code,
                    'error': 'Organization not found',
                })
                continue

            # Allowed-domain check: segment1 (Org)
            allowed = allowed_ids_map.get('segment1')
            if allowed is not None and segment1.id not in allowed:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Org Code',
                    'value': org_code,
                    'error': 'Value not in allowed domain for this segment',
                })
                continue

            if program_code and not segment3:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Program',
                    'value': program_code,
                    'error': 'Program not found',
                })
            elif segment3:
                # Allowed-domain check: segment3 (Program)
                allowed = allowed_ids_map.get('segment3')
                if allowed is not None and segment3.id not in allowed:
                    errors.append({
                        'row': row_idx,
                        'org_code': org_code,
                        'description': segment1.name,
                        'column': 'Program',
                        'value': program_code,
                        'error': 'Value not in allowed domain for this segment',
                    })

            if geo_code and not segment4:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Geo-Location',
                    'value': geo_code,
                    'error': 'Geo-Location not found',
                })
            elif segment4:
                # Allowed-domain check: segment4 (Geo-Location)
                allowed = allowed_ids_map.get('segment4')
                if allowed is not None and segment4.id not in allowed:
                    errors.append({
                        'row': row_idx,
                        'org_code': org_code,
                        'description': segment1.name,
                        'column': 'Geo-Location',
                        'value': geo_code,
                        'error': 'Value not in allowed domain for this segment',
                    })

            if sof_code and not segment5:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Source of Fund',
                    'value': sof_code,
                    'error': 'Source of Fund not found',
                })
            elif segment5:
                # Allowed-domain check: segment5 (Source of Fund)
                allowed = allowed_ids_map.get('segment5')
                if allowed is not None and segment5.id not in allowed:
                    errors.append({
                        'row': row_idx,
                        'org_code': org_code,
                        'description': segment1.name,
                        'column': 'Source of Fund',
                        'value': sof_code,
                        'error': 'Value not in allowed domain for this segment',
                    })

            if project_code and not segment6:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Project',
                    'value': project_code,
                    'error': 'Project not found',
                })
            elif segment6:
                # Allowed-domain check: segment6 (Project)
                allowed = allowed_ids_map.get('segment6')
                if allowed is not None and segment6.id not in allowed:
                    errors.append({
                        'row': row_idx,
                        'org_code': org_code,
                        'description': segment1.name,
                        'column': 'Project',
                        'value': project_code,
                        'error': 'Value not in allowed domain for this segment',
                    })

            try:
                amount = float(amount or 0)
            except (ValueError, TypeError):
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Proposed Amount',
                    'value': amount,
                    'error': 'Invalid numeric value',
                })
                continue

            # =========================
            # FIND EXISTING RECORD ONLY
            # =========================
            rec = Organization.search([
                ('tier2_line_id', '=', self.tier2_line_id.id),
                ('segment1', '=', segment1.id),
                ('year_type', '=', self.year_type),
            ], limit=1)

            if not rec:
                errors.append({
                    'row': row_idx,
                    'org_code': org_code,
                    'description': segment1.name,
                    'column': 'Org Code',
                    'value': org_code,
                    'error': 'Organization detail record does not exist',
                })
                continue

            # =========================
            # UPDATE ONLY
            # =========================
            vals = {
                'segment3': segment3.id if segment3 else False,
                'segment4': segment4.id if segment4 else False,
                'segment5': segment5.id if segment5 else False,
                'segment6': segment6.id if segment6 else False,
                'proposed_amount': amount,
            }

            rec.write(vals)
            updated += 1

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
        # SUCCESS
        # =========================
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Complete — %s') % self._get_record_name(),
                'message': _('%s records updated.') % updated,
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    # =========================
    # ERROR REPORT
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
        ws['A1'] = f"Import Validation Errors \u2014 {self._get_record_name()}"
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
            'error_file_name': False,
            'template': False,
            'template_name': False,
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }