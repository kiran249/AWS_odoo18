from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import base64
import io


class ApprovedBudgetSummaryImportWizard(models.TransientModel):
    _name = 'approved.budget.summary.import.wizard'
    _description = 'Import Approved Budget Summary (approved_amount) from Excel'

    # =========================
    # FIELDS
    # =========================
    approved_budget_id = fields.Many2one(
        'approved.budget',
        required=True,
    )

    template = fields.Binary(required=True, string='Excel File')
    template_name = fields.Char()

    error_count = fields.Integer(readonly=True)
    error_file = fields.Binary(readonly=True)
    error_file_name = fields.Char(readonly=True)

    state = fields.Selection([
        ('upload', 'Upload'),
        ('error', 'Errors Found'),
    ], default='upload')

    approved_budget_display_name = fields.Char(
        string='Approved Budget', readonly=True,
    )

    # =========================
    # DEFAULTS
    # =========================
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        budget_id = ctx.get('default_approved_budget_id')
        if budget_id:
            budget = self.env['approved.budget'].browse(budget_id)
            res['approved_budget_display_name'] = budget.display_name or budget.name
        return res

    # =========================
    # HELPERS
    # =========================
    def _get_record_name(self):
        return (
            self.approved_budget_id.display_name
            or self.approved_budget_id.name
            or ''
        )

    def _get_safe_name(self):
        return self._get_record_name().replace('/', '_')

    # =========================
    # ALLOWED-DOMAIN HELPER
    # =========================
    def _get_allowed_analytic_ids_for_segment(self, seg_field):
        """
        Return a set of analytic.account IDs the current user is allowed to
        use for the given segment field.  Mirrors the restriction applied in
        the form view via get_views().

        Returns None when the user has no restriction → anything goes.
        Returns a set (possibly empty) when an explicit allow-list is configured.
        """
        user = self.env.user
        allowed_field = f'allowed_{seg_field}_ids'

        if not hasattr(user, allowed_field):
            return None

        allowed_values = getattr(user, allowed_field)
        if not allowed_values:
            return None

        allowed_records = self.env['account.analytic.account'].search([
            ('id', 'child_of', allowed_values.ids),
            ('block_entries', '=', False),
        ])
        return set(allowed_records.ids)

    # =========================
    # TEMPLATE VALIDATION
    # =========================
    def _find_template_info(self, wb):
        """Locate the 'Data: ...' metadata line written by the exporter."""
        for ws in wb.worksheets:
            for row in ws.iter_rows(min_row=1, max_row=100, values_only=True):
                for cell in row:
                    if cell and isinstance(cell, str) and 'data:' in cell.lower():
                        return cell.lower()
        return ''

    def _validate_template(self, wb):
        info = self._find_template_info(wb)
        if not info:
            raise ValidationError(_(
                "Invalid template: Missing metadata (Data: ...).\n\n"
                "Please export a fresh template using 'Export Template' "
                "and import that file."
            ))

        parts = [p.strip() for p in info.replace('data:', '').split('|')]

        tmpl_budget_id = parts[1].strip() if len(parts) > 1 else ''
        if tmpl_budget_id and tmpl_budget_id != str(self.approved_budget_id.id):
            raise ValidationError(_(
                "Wrong template uploaded.\n\n"
                "This file belongs to a different Approved Budget record.\n"
                "Please export a fresh template for '%s'."
            ) % self._get_record_name())

            # Expect: 'Data: approved_budget | <budget_name> | FY: <year>'
            parts = [p.strip() for p in info.replace('data:', '').split('|')]

        # model_tag = parts[0].strip() if parts else ''
        # if model_tag != 'approved_budget':
        #     raise ValidationError(_(
        #         "Wrong template uploaded.\n\n"
        #         "This file was not exported from the Approved Budget Summary.\n"
        #         "Please use 'Export Template' from the Summary page."
        #     ))

        # Verify the budget ID tag embedded in the metadata
        tmpl_budget_id = ''
        if len(parts) > 1:
            tmpl_budget_id = parts[1].strip()

        if tmpl_budget_id and tmpl_budget_id != str(self.approved_budget_id.id):
            raise ValidationError(_(
                "Wrong template uploaded.\n\n"
                "This file belongs to a different Approved Budget record.\n"
                "Please export a fresh template for '%s'."
            ) % self._get_record_name())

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

        self._validate_template(wb)

        # Pick the data sheet (not the Instructions sheet)
        ws = wb['Approved Budget Summary'] if 'Approved Budget Summary' in wb.sheetnames else wb.worksheets[0]

        # =========================
        # READ HEADER
        # =========================
        header = [
            str(c.value).strip().lower() if c.value else ''
            for c in ws[1]
        ]

        def _col(name):
            return next((i for i, h in enumerate(header) if h == name), None)

        org_idx          = _col('org code')
        sof_idx          = _col('source of fund code')
        ceiling_type_idx = _col('ceiling type code')
        planned_idx      = next((i for i, h in enumerate(header) if 'planned amount' in h), None)
        amt_idx          = next((i for i, h in enumerate(header) if 'approved amount' in h), None)

        if org_idx is None or amt_idx is None:
            raise UserError(_(
                "Template columns are missing (expected 'Org Code' and 'Approved Amount').\n"
                "Please re-export a fresh template."
            ))

        empty_mode = sof_idx is not None  # exporter adds SoF column only for empty-template export

        Analytic       = self.env['account.analytic.account']
        AnalyticPlan   = self.env['account.analytic.plan']
        CeilingType    = self.env['budget.ceiling.type']
        SummaryLine    = self.env['approved.budget.line']

        allowed_segment1 = self._get_allowed_analytic_ids_for_segment('segment1')

        # Resolve the segment field tied to the Source of Fund plan (for create path)
        sof_segment_field = False
        if empty_mode:
            sof_plan = AnalyticPlan.search([('source_of_fund', '=', True)], limit=1)
            sof_segment_field = sof_plan.segments if sof_plan else False

        errors  = []
        updated = 0
        created = 0

        for row_idx, row in enumerate(
            ws.iter_rows(min_row=2, values_only=True), start=2
        ):
            if not any(row):
                break

            org_code = str(row[org_idx] or '').strip() if org_idx is not None else ''
            ceiling_type_code = (
                str(row[ceiling_type_idx] or '').strip()
                if ceiling_type_idx is not None else ''
            )
            sof_code = (
                str(row[sof_idx] or '').strip()
                if sof_idx is not None else ''
            )
            amount = row[amt_idx] if amt_idx is not None else 0

            if not org_code:
                continue

            # ── Org / segment1 ──
            segment1 = Analytic.search([
                ('code', '=', org_code),
                ('block_entries', '=', False),
            ], limit=1)
            if not segment1:
                errors.append({
                    'row': row_idx, 'org_code': org_code, 'description': '',
                    'column': 'Org Code', 'value': org_code,
                    'error': 'Organization not found',
                })
                continue
            if allowed_segment1 is not None and segment1.id not in allowed_segment1:
                errors.append({
                    'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                    'column': 'Org Code', 'value': org_code,
                    'error': 'Value not in allowed domain for this user',
                })
                continue

            # ── Ceiling type ──
            ceiling_type = False
            if ceiling_type_code:
                ceiling_type = CeilingType.search([('code', '=', ceiling_type_code)], limit=1)
                if not ceiling_type:
                    errors.append({
                        'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                        'column': 'Ceiling Type Code', 'value': ceiling_type_code,
                        'error': 'Ceiling Type not found',
                    })
                    continue

            # ── Source of Fund (empty-mode only) ──
            sof_segment = False
            if empty_mode:
                if not sof_code:
                    errors.append({
                        'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                        'column': 'Source of Fund Code', 'value': sof_code,
                        'error': 'Source of Fund Code is required',
                    })
                    continue
                if not sof_segment_field:
                    errors.append({
                        'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                        'column': 'Source of Fund Code', 'value': sof_code,
                        'error': 'No analytic plan is marked as Source of Fund',
                    })
                    continue
                sof_segment = Analytic.search([
                    ('code', '=', sof_code),
                    ('block_entries', '=', False),
                ], limit=1)
                if not sof_segment:
                    errors.append({
                        'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                        'column': 'Source of Fund Code', 'value': sof_code,
                        'error': 'Source of Fund not found',
                    })
                    continue

            # ── Amount ──
            try:
                amount = float(amount or 0)
            except (ValueError, TypeError):
                errors.append({
                    'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                    'column': 'Approved Amount', 'value': amount,
                    'error': 'Invalid numeric value',
                })
                continue

            # ── Find existing summary line ──
            domain = [
                ('approved_budget_id', '=', self.approved_budget_id.id),
                ('budget_type', '=', 'summary'),
                ('segment1', '=', segment1.id),
            ]
            if ceiling_type:
                domain.append(('budget_ceiling_type_id', '=', ceiling_type.id))
            if empty_mode and sof_segment and sof_segment_field:
                domain.append((sof_segment_field, '=', sof_segment.id))

            rec = SummaryLine.search(domain, limit=1)

            # Validate amount vs planned (for update path we use rec.planned_amount;
            # for create path we use the sheet's planned_amount)
            if rec:
                planned = rec.planned_amount or 0.0
            else:
                planned_raw = row[planned_idx] if planned_idx is not None else 0
                try:
                    planned = float(planned_raw or 0)
                except (ValueError, TypeError):
                    errors.append({
                        'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                        'column': 'Planned Amount', 'value': planned_raw,
                        'error': 'Invalid numeric value',
                    })
                    continue

            if amount > planned:
                errors.append({
                    'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                    'column': 'Approved Amount', 'value': amount,
                    'error': (
                        f'Approved Amount ({amount:,.2f}) exceeds '
                        f'Planned Amount ({planned:,.2f})'
                    ),
                })
                continue

            if rec:
                rec.write({'approved_amount': amount})
                updated += 1
            else:
                if not empty_mode:
                    errors.append({
                        'row': row_idx, 'org_code': org_code, 'description': segment1.name,
                        'column': 'Org Code', 'value': org_code,
                        'error': (
                            'Summary line not found for this Org / Ceiling Type combination. '
                            'Fetch from State Budget Statement first.'
                        ),
                    })
                    continue

                vals = {
                    'approved_budget_id': self.approved_budget_id.id,
                    'budget_type': 'summary',
                    'segment1': segment1.id,
                    'budget_ceiling_type_id': ceiling_type.id if ceiling_type else False,
                    'planned_amount': planned,
                    'approved_amount': amount,
                }
                if sof_segment_field and sof_segment:
                    vals[sof_segment_field] = sof_segment.id
                SummaryLine.create(vals)
                created += 1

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
    # ERROR REPORT
    # =========================
    def _generate_error_report(self, errors):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        ws = wb.active

        title_fill = PatternFill(start_color='C00000', fill_type='solid')
        header_fill = PatternFill(start_color='4472C4', fill_type='solid')
        highlight = PatternFill(start_color='FFF2CC', fill_type='solid')
        center = Alignment(horizontal='center')

        ws.merge_cells('A1:G1')
        ws['A1'] = f"Import Validation Errors — {self._get_record_name()}"
        ws['A1'].fill = title_fill
        ws['A1'].font = Font(color='FFFFFF', bold=True)
        ws['A1'].alignment = center

        ws['A3'] = 'Total Errors:'
        ws['B3'] = len(errors)

        headers = ['#', 'Org Code', 'Description', 'Row', 'Column', 'Invalid Value', 'Error']
        for i, h in enumerate(headers, 1):
            cell = ws.cell(5, i, h)
            cell.fill = header_fill
            cell.font = Font(color='FFFFFF', bold=True)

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

        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            ws.column_dimensions[col_letter].width = min(max_len + 4, 60)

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
