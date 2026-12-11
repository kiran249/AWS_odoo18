# -*- coding: utf-8 -*-
import base64
import io

from odoo import fields, models,_
from odoo.exceptions import UserError

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, Protection
except ImportError:
    openpyxl = None


# ─────────────────────────────────────────────────────────────────────────────
# Static column registry
#
# Segment headers are REPLACED at runtime by _make_columns() which queries
# account.analytic.plan exactly as BudgetPlanningLine.get_views() does.
# Segments whose plan is not in company.allowed_analytic_plan_ids are skipped
# (not exported and not expected on import).
#
# Each tuple: (excel_header, field_name, comodel, skip_on_import)
# ─────────────────────────────────────────────────────────────────────────────
_SEGMENT_COLUMNS = [
    ('Segment 1',  'segment1',  'account.analytic.account', False),
    ('Segment 2',  'segment2',  'account.analytic.account', False),
    ('Segment 3',  'segment3',  'account.analytic.account', False),
    ('Segment 4',  'segment4',  'account.analytic.account', False),
    ('Segment 5',  'segment5',  'account.analytic.account', False),
    ('Segment 6',  'segment6',  'account.analytic.account', False),
    ('Segment 7',  'segment7',  'account.analytic.account', False),
    ('Segment 8',  'segment8',  'account.analytic.account', False),
    ('Segment 9',  'segment9',  'account.analytic.account', False),
    ('Segment 10', 'segment10', 'account.analytic.account', False),
]

_FIXED_COLUMNS = [
    ('Account Code', 'account_id',   'account.account', False),
    ('FY-2 Amount',  'amt_minus_2',  None,              True),   # skip on import
    ('FY-1 Amount',  'amt_minus_1',  None,              True),   # skip on import
    ('FY Amount',    'amt_current',  None,              False),
    ('FY+1 Amount',  'amt_plus_1',   None,              False),
    ('FY+2 Amount',  'amt_plus_2',   None,              False),
]

# Hidden sentinel column in col A that carries the DB id of each existing row
_ROW_ID_HEADER = '__row_id__'

# The only fields writable for rows that already exist in the DB
_EXISTING_ROW_EDITABLE_FIELDS = {'amt_current', 'amt_plus_1', 'amt_plus_2'}


class BudgetPlanningLineDetailImportWizard(models.TransientModel):
    _name = 'budget.planning.line.detail.import.wizard'
    _description = 'Import Budget Planning Line Details from Excel'

    planning_line_id = fields.Many2one(
        'budget.planning.line',
        string='Planning Line',
        required=True,
    )
    file = fields.Binary(string='Excel File (.xlsx)', required=True)
    file_name = fields.Char(string='File Name')
    error_count = fields.Integer(string='Error Count', readonly=True)
    error_file = fields.Binary(string='Error Report', readonly=True)
    error_file_name = fields.Char(string='Error Report Filename', readonly=True)
    state = fields.Selection(
        [('upload', 'Upload'), ('error', 'Errors Found')],
        default='upload',
    )

    # ─────────────────────────────────────────────────────────────────────────
    # Column-list builder
    # ─────────────────────────────────────────────────────────────────────────

    def _make_columns(self, year):
        """
        Build the ordered column list for this company/user context.

        1.  Segment columns:
              - Query account.analytic.plan where plan.segments == 'segmentN'
              - Only include segments whose plan is in company.allowed_analytic_plan_ids
                (mirrors the column_invisible logic in BudgetPlanningLine.get_views)
              - Use plan.name as the Excel header (same as get_views sets the string attr)

        2.  Fixed columns (Account Code, amounts):
              - FY amount headers are replaced with year-specific labels when year is known.
        """
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        # Build plan lookup: field_name → plan.name  (only for allowed plans)
        plan_for_segment = {}
        for seg_header, seg_field, seg_comodel, seg_skip in _SEGMENT_COLUMNS:
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', seg_field)], limit=1
            )
            if plan and plan in company_allowed_plans:
                plan_for_segment[seg_field] = plan.name or seg_field.capitalize()

        # Segment columns — only those with an allowed plan, using plan name as header
        seg_cols = []
        for seg_header, seg_field, seg_comodel, seg_skip in _SEGMENT_COLUMNS:
            if seg_field in plan_for_segment:
                seg_cols.append((plan_for_segment[seg_field], seg_field, seg_comodel, seg_skip))
        # If no plans configured at all, fall back to all segments with generic names
        if not seg_cols:
            seg_cols = list(_SEGMENT_COLUMNS)

        # Amount header labels (FY-aware)
        if year:
            amt_label_map = {
                'amt_minus_2': f'{year - 2} Actual Amount',
                'amt_minus_1': f'{year - 1} Approved Amount',
                'amt_current': f'{year} Planned Amount',
                'amt_plus_1':  f'{year + 1} Projected Amount',
                'amt_plus_2':  f'{year + 2} Projected Amount',
            }
        else:
            amt_label_map = {}

        fixed_cols = []
        for hdr, fld, cmodel, skip in _FIXED_COLUMNS:
            fixed_cols.append((amt_label_map.get(fld, hdr), fld, cmodel, skip))

        return seg_cols + fixed_cols

    # ─────────────────────────────────────────────────────────────────────────
    # Misc helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _get_year(self):
        fy = self.planning_line_id.planning_id.fiscal_year_id
        if fy:
            if fy.date_from:
                return fy.date_from.year
            if fy.date_to:
                return fy.date_to.year
        return None

    def _export_value(self, detail, field_name, comodel):
        """Scalar value for one Excel cell. M2O → code of related record."""
        if comodel == 'account.account':
            acc = detail.with_context(show_parent_account=True).sudo().account_id
            return acc.code if acc else ''
        if comodel == 'account.analytic.account':
            rel = getattr(detail, field_name)
            return rel.code if rel else ''
        val = getattr(detail, field_name, None)
        return val if val is not None else 0.0

    def _build_header_lookup(self, columns):
        """
        Build dict: header_string -> (field_name, comodel, skip).

        Two layers:
          1. Exact headers from _make_columns (plan names + year-prefixed amounts).
          2. Base _SEGMENT_COLUMNS + _FIXED_COLUMNS generic headers as fallback
             ('Segment 1', 'FY Amount', etc.).
        Year-pattern regex matching is handled separately in _map_file_headers.
        """
        lookup = {}
        # Primary: headers as produced by _make_columns / action_export
        for header, field, comodel, skip in columns:
            lookup[header] = (field, comodel, skip)
            lookup[f'{header} [read-only]'] = (field, comodel, True)
        # Fallback: base generic segment headers
        for header, field, comodel, skip in _SEGMENT_COLUMNS:
            lookup.setdefault(header, (field, comodel, skip))
            lookup.setdefault(f'{header} [read-only]', (field, comodel, True))
        # Fallback: base generic fixed column headers
        for header, field, comodel, skip in _FIXED_COLUMNS:
            lookup.setdefault(header, (field, comodel, skip))
            lookup.setdefault(f'{header} [read-only]', (field, comodel, True))
        return lookup

    def _map_file_headers(self, file_header, header_lookup):
        """
        Map file column indices to (field_name, comodel, skip) tuples.

        Matching order (first match wins for each column):
          a) Exact match from header_lookup (plan names + year-prefixed amounts
             + generic fallbacks, all registered by _build_header_lookup).
          b) Year-pattern regex: headers like '2024 Planned Amount',
             '2025 Projected Amount', '2023 Actual Amount', '2024 Approved Amount'
             are mapped to their canonical field names regardless of the year digit.

        Returns dict: col_index (0-based) -> (field_name, comodel, skip)
        """
        import re

        # Regex patterns to recognise year-prefixed amount headers from any export year
        YEAR_PATTERNS = [
            (re.compile(r'^\d{4} Actual Amount$', re.IGNORECASE), 'amt_minus_2', None, True),
            (re.compile(r'^\d{4} Approved Amount$', re.IGNORECASE), 'amt_minus_1', None, True),
            (re.compile(r'^\d{4} Planned Amount$', re.IGNORECASE), 'amt_current', None, False),
            (re.compile(r'^\d{4} Projected Amount$', re.IGNORECASE), None, None, False),
            # "Projected Amount" matches two fields (FY+1 and FY+2); handled below by order
        ]

        # Build ordered list of projected-amount field names so the first
        # 'Projected Amount' column seen maps to amt_plus_1 and the second to amt_plus_2
        projected_fields = ['amt_plus_1', 'amt_plus_2']
        projected_seen = []

        col_map = {}
        for col_idx, h in enumerate(file_header):
            h = h.strip() if h else ''

            # a) Exact / registered match
            if h in header_lookup:
                col_map[col_idx] = header_lookup[h]
                continue

            # b) Year-pattern match
            matched = False
            for pattern, field_name, comodel, skip in YEAR_PATTERNS:
                if pattern.match(h):
                    if field_name is None:
                        # "Projected Amount" — assign in order: amt_plus_1 then amt_plus_2
                        if len(projected_seen) < len(projected_fields):
                            field_name = projected_fields[len(projected_seen)]
                            projected_seen.append(field_name)
                        else:
                            break  # more projected columns than expected — ignore
                    col_map[col_idx] = (field_name, comodel, skip)
                    matched = True
                    break

            # Arrears / Surplus — simple case-insensitive match
            if not matched:
                hl = h.lower()
                if hl == 'arrears':
                    col_map[col_idx] = ('arrears', None, False)
                elif hl == 'surplus':
                    col_map[col_idx] = ('surplus', None, False)

        return col_map

    # ─────────────────────────────────────────────────────────────────────────
    # EXPORT
    # ─────────────────────────────────────────────────────────────────────────

    # def action_export(self):
    #     self.ensure_one()
    #     if not openpyxl:
    #         raise UserError(_('openpyxl library is required. Install with: pip install openpyxl'))
    #
    #     line = self.planning_line_id
    #     details = line.detail_line_ids
    #     year = self._get_year()
    #     budget_category = line.planning_id.budget_category
    #
    #     # ── Build columns in EXACT form-view order ────────────────────────────
    #     # Form view order:
    #     #   segment1..10 → account_id → [arrears] → [surplus] → amt_minus_2
    #     #   → amt_minus_1 → amt_current → amt_plus_1 → amt_plus_2
    #     #
    #     # Tuple: (excel_header, field_name, comodel, readonly_on_existing_row)
    #     # readonly_on_existing_row=True  → cell locked when row already exists in DB
    #     # readonly_on_existing_row=False → cell editable regardless
    #
    #     # Resolve allowed segment columns (mirrors get_views() logic)
    #     company_allowed_plans = self.env.company.allowed_analytic_plan_ids
    #     plan_for_segment = {}
    #     for _, seg_field, _, _ in _SEGMENT_COLUMNS:
    #         plan = self.env['account.analytic.plan'].search(
    #             [('segments', '=', seg_field)], limit=1
    #         )
    #         if plan and plan in company_allowed_plans:
    #             plan_for_segment[seg_field] = plan.name or seg_field.capitalize()
    #
    #     # Fall back to all generic segment names if none configured
    #     if not plan_for_segment:
    #         for seg_header, seg_field, _, _ in _SEGMENT_COLUMNS:
    #             plan_for_segment[seg_field] = seg_header
    #
    #     # Year-aware amount labels
    #     if year:
    #         amt_labels = {
    #             'amt_minus_2': f'{year - 2} Actual Amount',
    #             'amt_minus_1': f'{year - 1} Approved Amount',
    #             'amt_current': f'{year} Planned Amount',
    #             'amt_plus_1': f'{year + 1} Projected Amount',
    #             'amt_plus_2': f'{year + 2} Projected Amount',
    #         }
    #     else:
    #         amt_labels = {
    #             'amt_minus_2': 'FY-2 Actual Amount',
    #             'amt_minus_1': 'FY-1 Approved Amount',
    #             'amt_current': 'FY Planned Amount',
    #             'amt_plus_1': 'FY+1 Projected Amount',
    #             'amt_plus_2': 'FY+2 Projected Amount',
    #         }
    #
    #     # Segments (form view order: segment1 → segment10)
    #     columns = []
    #     for seg_header, seg_field, seg_comodel, _ in _SEGMENT_COLUMNS:
    #         if seg_field in plan_for_segment:
    #             columns.append((
    #                 plan_for_segment[seg_field],  # header
    #                 seg_field,  # field
    #                 seg_comodel,  # comodel
    #                 True,  # readonly on existing rows (M2O locked)
    #             ))
    #
    #     # account_id (locked on existing rows — used as import key)
    #     columns.append(('Account Code', 'account_id', 'account.account', True))
    #
    #     # arrears / surplus — only for technical_budget (mirrors column_invisible)
    #     if budget_category == 'technical_budget':
    #         columns.append(('Arrears', 'arrears', None, False))
    #         columns.append(('Surplus', 'surplus', None, False))
    #
    #     # Amount columns — amt_minus_2 and amt_minus_1 are readonly on existing rows
    #     # (they are fetched via "Fetch Previous Year Amounts" button, not manually entered)
    #     columns.append((amt_labels['amt_minus_2'], 'amt_minus_2', None, True))
    #     columns.append((amt_labels['amt_minus_1'], 'amt_minus_1', None, True))
    #     columns.append((amt_labels['amt_current'], 'amt_current', None, False))
    #     columns.append((amt_labels['amt_plus_1'], 'amt_plus_1', None, False))
    #     columns.append((amt_labels['amt_plus_2'], 'amt_plus_2', None, False))
    #
    #     # ── Smart export mode ─────────────────────────────────────────────────
    #     # If NO detail lines exist → "blank template" mode: export only the
    #     # header + blank editable rows so the user can fill and import fresh.
    #     # If lines exist → "edit existing" mode: data rows with locked M2O
    #     # cells, editable amount cells, PLUS blank rows at the bottom for
    #     # adding new entries.
    #     has_data = bool(details)
    #     BLANK_ROWS_TO_ADD = 0  # extra blank rows appended for new-line entry
    #
    #     # ── Styles ────────────────────────────────────────────────────────────
    #     header_font = Font(bold=True, color='FFFFFF', size=11, name='Arial')
    #     header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    #     readonly_font = Font(name='Arial', size=10, color='595959')
    #     readonly_fill = PatternFill(start_color='E8E8E8', end_color='E8E8E8', fill_type='solid')
    #     editable_font = Font(name='Arial', size=10)
    #     editable_fill = PatternFill(start_color='FFFDE7', end_color='FFFDE7', fill_type='solid')
    #     blank_fill = PatternFill(start_color='F0FFF0', end_color='F0FFF0', fill_type='solid')
    #     data_font = Font(name='Arial', size=10)
    #     thin_border = Border(
    #         left=Side(style='thin', color='D0D0D0'),
    #         right=Side(style='thin', color='D0D0D0'),
    #         top=Side(style='thin', color='D0D0D0'),
    #         bottom=Side(style='thin', color='D0D0D0'),
    #     )
    #     center = Alignment(horizontal='center', vertical='center')
    #     left_aln = Alignment(horizontal='left', vertical='center')
    #     right_aln = Alignment(horizontal='right', vertical='center')
    #     locked_prot = Protection(locked=True)
    #     unlocked_prot = Protection(locked=False)
    #
    #     wb = openpyxl.Workbook()
    #     ws = wb.active
    #     ws.title = 'Line Details'
    #
    #     # ── Header row (always locked) ────────────────────────────────────────
    #     for col_idx, (header, field, comodel, ro_existing) in enumerate(columns, 1):
    #         cell = ws.cell(row=1, column=col_idx, value=header)
    #         cell.font = header_font
    #         cell.fill = header_fill
    #         cell.alignment = center
    #         cell.border = thin_border
    #         cell.protection = locked_prot
    #     ws.row_dimensions[1].height = 22
    #
    #     # ── Data rows (existing detail lines) ─────────────────────────────────
    #     next_row = 2
    #     if has_data:
    #         for detail in details:
    #             for col_idx, (header, field, comodel, ro_existing) in enumerate(columns, 1):
    #                 # Resolve display value
    #                 if comodel == 'account.account':
    #                     acc = detail.with_context(show_parent_account=True).sudo().account_id
    #                     val = acc.code if acc else ''
    #                 elif comodel == 'account.analytic.account':
    #                     rel = getattr(detail, field)
    #                     val = rel.code if rel else ''
    #                 else:
    #                     val = getattr(detail, field, None)
    #                     val = val if val is not None else 0.0
    #
    #                 cell = ws.cell(row=next_row, column=col_idx, value=val)
    #                 cell.border = thin_border
    #
    #                 if ro_existing:
    #                     # M2O / historical amount: locked for existing rows
    #                     cell.font = readonly_font
    #                     cell.fill = readonly_fill
    #                     cell.protection = locked_prot
    #                     cell.alignment = left_aln if comodel else right_aln
    #                 else:
    #                     # Editable amount/monetary field
    #                     cell.font = editable_font
    #                     cell.fill = editable_fill
    #                     cell.protection = unlocked_prot
    #                     if not comodel:
    #                         cell.number_format = '#,##0.00'
    #                     cell.alignment = right_aln
    #
    #             next_row += 1
    #
    #     # ── Blank rows for new-line entry ─────────────────────────────────────
    #     # In blank-template mode: add enough blank rows for data entry.
    #     # In data mode: add trailing blank rows so user can append new lines.
    #     if not has_data:
    #         for _ in range(1000):
    #             for col_idx, (header, field, comodel, ro_existing) in enumerate(columns, 1):
    #                 cell = ws.cell(row=next_row, column=col_idx, value=None)
    #                 cell.border = thin_border
    #                 cell.fill = blank_fill
    #                 cell.protection = unlocked_prot
    #                 cell.font = data_font
    #                 cell.alignment = left_aln if comodel else right_aln
    #                 if not comodel:
    #                     cell.number_format = '#,##0.00'
    #             next_row += 1
    #
    #     # ── Sheet protection (header locked; data + blank rows unlocked) ──────
    #     ws.protection.sheet = True
    #     ws.protection.password = ''
    #     ws.protection.enable()
    #     ws.protection.selectLockedCells = False
    #     ws.protection.selectUnlockedCells = False
    #
    #     # ── Column widths ─────────────────────────────────────────────────────
    #     for col_idx, (header, field, comodel, _) in enumerate(columns, 1):
    #         col_letter = openpyxl.utils.get_column_letter(col_idx)
    #         ws.column_dimensions[col_letter].width = 26 if comodel else 22
    #
    #     ws.freeze_panes = ws.cell(row=2, column=1)
    #
    #     # ── Instructions sheet ────────────────────────────────────────────────
    #     m2o_headers = [h for h, f, c, ro in columns if c]
    #     ws_info = wb.create_sheet(title='Instructions')
    #     ws_info.column_dimensions['A'].width = 100
    #
    #     info_title_font = Font(bold=True, size=13, color='FFFFFF', name='Arial')
    #     info_title_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    #     info_legend_font = Font(bold=True, color='4472C4', size=11, name='Arial')
    #     info_note_font = Font(italic=True, color='333333', size=10, name='Arial')
    #
    #     title_cell = ws_info.cell(row=1, column=1,
    #                               value='Import Instructions \u2014 Planning Line Details')
    #     title_cell.font = info_title_font
    #     title_cell.fill = info_title_fill
    #     title_cell.alignment = Alignment(horizontal='center', vertical='center')
    #     ws_info.row_dimensions[1].height = 28
    #
    #     ws_info.cell(row=3, column=1, value='INSTRUCTIONS:').font = info_legend_font
    #
    #     mode_note = (
    #         'This file contains existing data. Edit yellow cells freely. '
    #     ) if has_data else (
    #         'No data exists yet. Fill in the green cells to create new records on import.'
    #     )
    #
    #     instructions = [
    #         mode_note,
    #         f'Many2one columns ({", ".join(m2o_headers)}) must contain the CODE of an existing record.',
    #         '  - Segment columns: code from account.analytic.account',
    #         '  - Account Code column: code from account.account',
    #         '  - Leave a cell blank to leave that field empty (allowed for optional segments).',
    #         'Grey cells on existing rows are locked \u2014 do not change Account Code or Segments for existing rows.',
    #         'Yellow cells are editable amounts for existing rows.',
    #         'Green cells are for adding brand-new rows.',
    #         'No two rows may have the same segment + account combination.',
    #         'Do NOT change the header row \u2014 column names are used to map data during import.',
    #         f'Fiscal year: {line.planning_id.fiscal_year_id.name or "N/A"}',
    #     ]
    #     for i, text in enumerate(instructions):
    #         ws_info.cell(row=4 + i, column=1,
    #                      value=f'  \u2022 {text}').font = info_note_font
    #
    #     # Colour legend
    #     legend_start = 4 + len(instructions) + 2
    #     ws_info.cell(row=legend_start, column=1, value='COLOUR LEGEND:').font = info_legend_font
    #
    #     samp_hdr = ws_info.cell(row=legend_start + 1, column=1, value='  Column Header (locked)')
    #     samp_hdr.fill = header_fill
    #     samp_hdr.font = Font(color='FFFFFF', name='Arial', size=10)
    #
    #     samp_ro = ws_info.cell(row=legend_start + 2, column=1,
    #                            value='  Read-only cell (grey) \u2014 locked for existing rows')
    #     samp_ro.fill = readonly_fill
    #     samp_ro.font = Font(color='595959', name='Arial', size=10)
    #
    #     samp_ed = ws_info.cell(row=legend_start + 3, column=1,
    #                            value='  Editable amount cell (yellow) \u2014 enter/update amounts here')
    #     samp_ed.fill = editable_fill
    #     samp_ed.font = Font(name='Arial', size=10)
    #
    #     samp_bl = ws_info.cell(row=legend_start + 4, column=1,
    #                            value='  New row cell (green) \u2014 fill to add a new line on import')
    #     samp_bl.fill = blank_fill
    #     samp_bl.font = Font(name='Arial', size=10)
    #
    #     # ── Save & return download ────────────────────────────────────────────
    #     output = io.BytesIO()
    #     wb.save(output)
    #     file_data = base64.b64encode(output.getvalue())
    #
    #     planning_name = line.planning_id.name or ''
    #     line_account = line.with_context(show_parent_account=True).sudo().account_id
    #     account_code = line_account.code if line_account else str(line.id)
    #     filename = f'Line_Details_{planning_name}_{account_code}.xlsx'
    #
    #     attachment = self.env['ir.attachment'].create({
    #         'name': filename,
    #         'type': 'binary',
    #         'datas': file_data,
    #         'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    #     })
    #     return {
    #         'type': 'ir.actions.act_url',
    #         'url': f'/web/content/{attachment.id}?download=true',
    #         'target': 'self',
    #     }
    def action_export(self):
        self.ensure_one()
        if not openpyxl:
            raise UserError(_('openpyxl library is required. Install with: pip install openpyxl'))

        line = self.planning_line_id
        details = line.detail_line_ids
        year = self._get_year()
        budget_category = line.planning_id.budget_category

        # ── Resolve allowed segment columns ──────────────────────────────────
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        plan_for_segment = {}
        for _, seg_field, _, _ in _SEGMENT_COLUMNS:
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', seg_field)], limit=1
            )
            if plan and plan in company_allowed_plans:
                plan_for_segment[seg_field] = plan.name or seg_field.capitalize()
        if not plan_for_segment:
            for seg_header, seg_field, _, _ in _SEGMENT_COLUMNS:
                plan_for_segment[seg_field] = seg_header

        # ── Year-aware amount labels ──────────────────────────────────────────
        if year:
            amt_labels = {
                'amt_minus_2': f'{year - 2} Actual Amount',
                'amt_minus_1': f'{year - 1} Approved Amount',
                'amt_current': f'{year} Planned Amount',
                'amt_plus_1': f'{year + 1} Projected Amount',
                'amt_plus_2': f'{year + 2} Projected Amount',
            }
        else:
            amt_labels = {
                'amt_minus_2': 'FY-2 Actual Amount',
                'amt_minus_1': 'FY-1 Approved Amount',
                'amt_current': 'FY Planned Amount',
                'amt_plus_1': 'FY+1 Projected Amount',
                'amt_plus_2': 'FY+2 Projected Amount',
            }

        # ── Build columns (form-view order) ──────────────────────────────────
        # Tuple: (excel_header, field_name, comodel)
        columns = []
        for seg_header, seg_field, seg_comodel, _ in _SEGMENT_COLUMNS:
            if seg_field in plan_for_segment:
                columns.append((plan_for_segment[seg_field], seg_field, seg_comodel))
        columns.append(('Account Code', 'account_id', 'account.account'))
        if budget_category == 'technical_budget':
            columns.append(('Arrears', 'arrears', None))
            columns.append(('Surplus', 'surplus', None))
        columns.append((amt_labels['amt_minus_2'], 'amt_minus_2', None))
        columns.append((amt_labels['amt_minus_1'], 'amt_minus_1', None))
        columns.append((amt_labels['amt_current'], 'amt_current', None))
        columns.append((amt_labels['amt_plus_1'], 'amt_plus_1', None))
        columns.append((amt_labels['amt_plus_2'], 'amt_plus_2', None))

        has_data = bool(details)

        # ── Styles ────────────────────────────────────────────────────────────
        header_font = Font(bold=True, color='FFFFFF', size=11, name='Arial')
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        # Existing rows — light blue tint so user can see these came from DB
        existing_font = Font(name='Arial', size=10, color='1A3A5C')
        existing_fill = PatternFill(start_color='DCE6F1', end_color='DCE6F1', fill_type='solid')
        # Blank rows — light green, freely editable for new entries
        blank_fill = PatternFill(start_color='F0FFF0', end_color='F0FFF0', fill_type='solid')
        data_font = Font(name='Arial', size=10)
        # Hidden ID column style — very light grey, small font, visually suppressed
        id_header_font = Font(bold=True, color='FFFFFF', size=8, name='Arial')
        id_header_fill = PatternFill(start_color='808080', end_color='808080', fill_type='solid')
        id_cell_font = Font(name='Arial', size=8, color='AAAAAA')
        id_cell_fill = PatternFill(start_color='F5F5F5', end_color='F5F5F5', fill_type='solid')
        thin_border = Border(
            left=Side(style='thin', color='D0D0D0'),
            right=Side(style='thin', color='D0D0D0'),
            top=Side(style='thin', color='D0D0D0'),
            bottom=Side(style='thin', color='D0D0D0'),
        )
        center = Alignment(horizontal='center', vertical='center')
        left_aln = Alignment(horizontal='left', vertical='center')
        right_aln = Alignment(horizontal='right', vertical='center')
        unlocked = Protection(locked=False)
        locked = Protection(locked=True)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Line Details'

        # ── Column layout ─────────────────────────────────────────────────────
        # Col 1       : __row_id__ (hidden sentinel — DB id for existing rows)
        # Col 2..N+1  : data columns
        ID_COL = 1
        DATA_START = 2
        total_cols = DATA_START - 1 + len(columns)

        # ── Header row (row 1) ────────────────────────────────────────────────
        # ID column header
        id_hdr = ws.cell(row=1, column=ID_COL, value=_ROW_ID_HEADER)
        id_hdr.font = id_header_font
        id_hdr.fill = id_header_fill
        id_hdr.alignment = center
        id_hdr.border = thin_border
        id_hdr.protection = locked

        # Data column headers
        for col_idx, (header, field, comodel) in enumerate(columns, DATA_START):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = thin_border
            cell.protection = locked
        ws.row_dimensions[1].height = 22

        # ── Existing data rows ────────────────────────────────────────────────
        next_row = 2
        if has_data:
            for detail in details:
                # Col 1: DB id (sentinel)
                id_cell = ws.cell(row=next_row, column=ID_COL, value=detail.id)
                id_cell.font = id_cell_font
                id_cell.fill = id_cell_fill
                id_cell.alignment = center
                id_cell.border = thin_border
                id_cell.protection = unlocked  # unlocked so sheet protection doesn't block edit

                # Data columns — all editable, blue-tinted to signal "from DB"
                for col_idx, (header, field, comodel) in enumerate(columns, DATA_START):
                    if comodel == 'account.account':
                        acc = detail.with_context(show_parent_account=True).sudo().account_id
                        val = acc.code if acc else ''
                    elif comodel == 'account.analytic.account':
                        rel = getattr(detail, field)
                        val = rel.code if rel else ''
                    else:
                        val = getattr(detail, field, None)
                        val = val if val is not None else 0.0

                    cell = ws.cell(row=next_row, column=col_idx, value=val)
                    cell.font = existing_font
                    cell.fill = existing_fill
                    cell.border = thin_border
                    cell.protection = unlocked
                    cell.alignment = left_aln if comodel else right_aln
                    if not comodel:
                        cell.number_format = '#,##0.00'

                next_row += 1

        # ── Blank rows for new entries ────────────────────────────────────────
        # Col 1 (ID): empty — import uses absence of ID to detect new rows
        for _ in range(1000):
            # ID cell — empty, unlocked
            id_cell = ws.cell(row=next_row, column=ID_COL, value=None)
            id_cell.font = id_cell_font
            id_cell.fill = id_cell_fill
            id_cell.border = thin_border
            id_cell.protection = unlocked

            for col_idx, (header, field, comodel) in enumerate(columns, DATA_START):
                cell = ws.cell(row=next_row, column=col_idx, value=None)
                cell.font = data_font
                cell.fill = blank_fill
                cell.border = thin_border
                cell.protection = unlocked
                cell.alignment = left_aln if comodel else right_aln
                if not comodel:
                    cell.number_format = '#,##0.00'
            next_row += 1

        # ── Sheet protection — only header row locked ─────────────────────────
        ws.protection.sheet = True
        ws.protection.password = ''
        ws.protection.enable()
        ws.protection.selectLockedCells = False
        ws.protection.selectUnlockedCells = False

        # ── Column widths — ID col narrow ─────────────────────────────────────
        # ws.column_dimensions[openpyxl.utils.get_column_letter(ID_COL)].width = 10
        id_col_letter = openpyxl.utils.get_column_letter(ID_COL)
        ws.column_dimensions[id_col_letter].width = 10
        ws.column_dimensions[id_col_letter].hidden = True
        for col_idx, (header, field, comodel) in enumerate(columns, DATA_START):
            ws.column_dimensions[
                openpyxl.utils.get_column_letter(col_idx)
            ].width = 26 if comodel else 22

        ws.freeze_panes = ws.cell(row=2, column=DATA_START)

        # ── Instructions sheet ────────────────────────────────────────────────
        m2o_headers = [h for h, f, c in columns if c]
        ws_info = wb.create_sheet(title='Instructions')
        ws_info.column_dimensions['A'].width = 100

        info_title_font = Font(bold=True, size=13, color='FFFFFF', name='Arial')
        info_title_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        info_legend_font = Font(bold=True, color='4472C4', size=11, name='Arial')
        info_note_font = Font(italic=True, color='333333', size=10, name='Arial')

        title_cell = ws_info.cell(row=1, column=1,
                                  value='Import Instructions \u2014 Planning Line Details')
        title_cell.font = info_title_font
        title_cell.fill = info_title_fill
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        ws_info.row_dimensions[1].height = 28

        ws_info.cell(row=3, column=1, value='INSTRUCTIONS:').font = info_legend_font

        instructions = [
            'Blue rows are existing records exported from the system. Edit any cell freely.',
            'Green rows are blank \u2014 fill them in to add new records on import.',
            # 'Column A (__row_id__) is used internally \u2014 do not modify it.',
            f'Many2one columns ({", ".join(m2o_headers)}) must contain the CODE of an existing record.',
            '  - Segment columns: code from account.analytic.account',
            '  - Account Code column: code from account.account',
            'If a blue row is unchanged it will be skipped on import (no unnecessary writes).',
            'If a blue row is changed it will update the existing record in the system.',
            'If a green row matches an existing record exactly, import will report it as a duplicate.',
            'Do NOT change the header row \u2014 column names are used to map data during import.',
            f'Fiscal year: {line.planning_id.fiscal_year_id.name or "N/A"}',
        ]
        for i, text in enumerate(instructions):
            ws_info.cell(row=4 + i, column=1,
                         value=f'  \u2022 {text}').font = info_note_font

        # Colour legend
        legend_start = 4 + len(instructions) + 2
        ws_info.cell(row=legend_start, column=1, value='COLOUR INDICATION:').font = info_legend_font

        samp_hdr = ws_info.cell(row=legend_start + 1, column=1, value='  Column Header (locked)')
        samp_hdr.fill = info_title_fill
        samp_hdr.font = Font(color='FFFFFF', name='Arial', size=10)

        samp_ex = ws_info.cell(row=legend_start + 2, column=1,
                               value='  Existing record (blue) \u2014 edit to update, leave unchanged to skip')
        samp_ex.fill = existing_fill
        samp_ex.font = Font(color='1A3A5C', name='Arial', size=10)

        samp_bl = ws_info.cell(row=legend_start + 3, column=1,
                               value='  New row (green) \u2014 fill to add a new record on import')
        samp_bl.fill = blank_fill
        samp_bl.font = Font(name='Arial', size=10)

        # ── Save & return ─────────────────────────────────────────────────────
        output = io.BytesIO()
        wb.save(output)
        file_data = base64.b64encode(output.getvalue())

        planning_name = line.planning_id.name or ''
        line_account = line.with_context(show_parent_account=True).sudo().account_id
        account_code = line_account.code if line_account else str(line.id)
        filename = f'Line_Details_{planning_name}_{account_code}.xlsx'

        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': file_data,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    # ─────────────────────────────────────────────────────────────────────────
    # IMPORT
    # ─────────────────────────────────────────────────────────────────────────

    # def action_import(self):
    #     """
    #     Parse the uploaded Excel and recreate detail lines from scratch.
    #
    #     Header matching (three layers so any exported file imports correctly):
    #       a) Exact match from _make_columns (plan names + year-prefixed amounts).
    #       b) Base DETAIL_COLUMNS fallback ('Segment 1', 'FY Amount', etc.).
    #       c) Year-pattern regex so any year-prefixed amount header is recognised.
    #
    #     Validation rules:
    #       1. Segment columns matched by account.analytic.account.code.
    #          Account Code column matched by account.account.code.
    #          Non-empty code with no match -> row error.
    #          Empty cell for a Many2one -> field set to False (allowed).
    #       2. amt_minus_2 / amt_minus_1 always skipped on import.
    #       3. Completely blank rows silently skipped.
    #       4. Duplicate = same segment + account combination (amounts ignored).
    #       5. ANY error -> abort, no records written, error Excel returned.
    #     """
    #     self.ensure_one()
    #     if not openpyxl:
    #         raise UserError(_('openpyxl library is required. Install with: pip install openpyxl'))
    #     if not self.file:
    #         raise UserError(_('Please upload an Excel file.'))
    #
    #     year = self._get_year()
    #     columns = self._make_columns(year)
    #
    #     # Build header lookup (exact + fallback)
    #     header_lookup = self._build_header_lookup(columns)
    #
    #     # Load workbook
    #     try:
    #         wb = openpyxl.load_workbook(
    #             io.BytesIO(base64.b64decode(self.file)), data_only=True
    #         )
    #     except Exception as e:
    #         raise UserError(_('Could not read the Excel file: %s') % str(e))
    #
    #     ws = wb.active
    #
    #     raw_rows = []
    #     for row in ws.iter_rows(values_only=True):
    #         if not any(v is not None and str(v).strip() != '' for v in row):
    #             break
    #         raw_rows.append(list(row))
    #
    #     if not raw_rows:
    #         raise UserError(_('The uploaded file is empty.'))
    #
    #     # Map file headers -> column definitions (exact + fallback + year-pattern)
    #     file_header = [str(h).strip() if h is not None else '' for h in raw_rows[0]]
    #     col_map = self._map_file_headers(file_header, header_lookup)
    #
    #     # Require Account Code column
    #     if not any(field == 'account_id' for _col_idx, (field, _cm, _sk) in col_map.items()):
    #         raise UserError(
    #             _('Required column "Account Code" not found in the uploaded file. '
    #               'Please use the template downloaded via Export Template.')
    #         )
    #
    #     # Pre-cache analytic account codes
    #     analytic_by_code = {}
    #     for rec in self.env['account.analytic.account'].search([]):
    #         if rec.code:
    #             analytic_by_code[rec.code.strip()] = rec.id
    #
    #     # PASS 1: Validate all rows
    #     errors = []
    #     parsed_rows = []
    #     seen_sigs = set()
    #
    #     for data_row_num, row in enumerate(raw_rows[1:], start=2):
    #
    #         def cell(i, _row=row):
    #             return _row[i] if i < len(_row) else None
    #
    #         # Blank row -> skip silently
    #         if not any(
    #                 cell(i) is not None and str(cell(i)).strip() != ''
    #                 for i in range(len(file_header))
    #         ):
    #             continue
    #
    #         row_errors = []
    #         vals = {}
    #
    #         for col_idx, (field_name, comodel, skip) in col_map.items():
    #             if skip:
    #                 continue
    #
    #             raw = cell(col_idx)
    #             raw_str = str(raw).strip() if raw is not None else ''
    #
    #             # Many2one: account.analytic.account
    #             if comodel == 'account.analytic.account':
    #                 if not raw_str:
    #                     vals[field_name] = False
    #                 else:
    #                     rec_id = analytic_by_code.get(raw_str)
    #                     if rec_id is None:
    #                         row_errors.append(
    #                             _('"%(col)s": no analytic account with code "%(code)s".',
    #                               col=file_header[col_idx], code=raw_str)
    #                         )
    #                     else:
    #                         vals[field_name] = rec_id
    #
    #             # Many2one: account.account
    #             elif comodel == 'account.account':
    #                 if not raw_str:
    #                     vals[field_name] = False
    #                 else:
    #                     acc = self.env['account.account'].with_context(
    #                         show_parent_account=True
    #                     ).search([('code', '=', raw_str)], limit=1)
    #                     if not acc:
    #                         row_errors.append(
    #                             _('"Account Code": no account found with code "%(code)s".',
    #                               code=raw_str)
    #                         )
    #                     else:
    #                         vals[field_name] = acc.id
    #
    #             # Monetary / numeric
    #             else:
    #                 if raw is None or raw_str == '':
    #                     vals[field_name] = 0.0
    #                 else:
    #                     try:
    #                         vals[field_name] = float(raw)
    #                     except (ValueError, TypeError):
    #                         row_errors.append(
    #                             _('"%(col)s": expected a number, got "%(val)s".',
    #                               col=file_header[col_idx], val=raw_str)
    #                         )
    #
    #         if row_errors:
    #             errors.append({
    #                 'excel_row': data_row_num,
    #                 'row_data': row,
    #                 'error': ' | '.join(row_errors),
    #             })
    #             parsed_rows.append(None)
    #             continue
    #
    #         # Fill any segment fields missing from the file with False
    #         for _hdr, f_name, f_comodel, f_skip in columns:
    #             if not f_skip and f_comodel == 'account.analytic.account' \
    #                     and f_name not in vals:
    #                 vals[f_name] = False
    #
    #         # Duplicate detection — amounts excluded, only key fields compared
    #         MONETARY_FIELDS = {'amt_minus_2', 'amt_minus_1', 'amt_current',
    #                            'amt_plus_1', 'amt_plus_2'}
    #         sig = frozenset(
    #             (k, v) for k, v in vals.items() if k not in MONETARY_FIELDS
    #         )
    #         if sig in seen_sigs:
    #             errors.append({
    #                 'excel_row': data_row_num,
    #                 'row_data': row,
    #                 'error': _('Duplicate row \u2014 another row has the same '
    #                            'segment and account combination.'),
    #             })
    #             parsed_rows.append(None)
    #             continue
    #
    #         seen_sigs.add(sig)
    #         parsed_rows.append(vals)
    #
    #     # Any errors -> produce error Excel, abort
    #     if errors:
    #         error_data = self._generate_error_report(errors, file_header, raw_rows[1:])
    #         self.write({
    #             'error_count': len(errors),
    #             'error_file': error_data,
    #             'error_file_name': f'import_errors_line_{self.planning_line_id.id}.xlsx',
    #             'state': 'error',
    #         })
    #         return {
    #             'type': 'ir.actions.act_window',
    #             'res_model': 'budget.planning.line.detail.import.wizard',
    #             'res_id': self.id,
    #             'view_mode': 'form',
    #             'target': 'new',
    #         }
    #
    #     # PASS 2: Write records
    #     self.planning_line_id.detail_line_ids.unlink()
    #
    #     created = 0
    #     for vals in parsed_rows:
    #         if vals is None:
    #             continue
    #         vals['parent_line_id'] = self.planning_line_id.id
    #         self.env['budget.planning.line.detail'].create(vals)
    #         created += 1
    #
    #     return {
    #         'type': 'ir.actions.client',
    #         'tag': 'display_notification',
    #         'params': {
    #             'title': _('Import Successful'),
    #             'message': _('%d detail line(s) imported successfully.', created),
    #             'type': 'success',
    #             'sticky': False,
    #             'next': {'type': 'ir.actions.act_window_close'},
    #         },
    #     }

    def _get_allowed_analytic_ids_for_segment(self, seg_field):
        """
        Return a set of allowed account.analytic.account IDs for a segment field,
        mirroring the domain logic in BudgetPlanningLine.get_views().

        Returns None if the segment plan is not in company allowed plans
        (meaning the segment is invisible and should be fully skipped).
        Returns a set of IDs if restricted, or an empty set meaning
        'all records under this plan are allowed'.
        """
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        plan = self.env['account.analytic.plan'].search(
            [('segments', '=', seg_field)], limit=1
        )
        if not plan or plan not in company_allowed_plans:
            return None  # segment not visible at all

        user = self.env.user
        allowed_field = f'allowed_{seg_field}_ids'
        allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
        allowed_ids = allowed_values.ids

        if allowed_ids:
            # child_of allowed_ids with block_entries=False
            allowed_records = self.env['account.analytic.account'].search([
                ('id', 'child_of', allowed_ids),
                ('block_entries', '=', False),
            ])
        else:
            # all records under this plan with block_entries=False
            allowed_records = self.env['account.analytic.account'].search([
                ('plan_id', '=', plan.id),
                ('block_entries', '=', False),
            ])
        return set(allowed_records.ids)

    def action_import(self):
        """
        Parse the uploaded Excel and recreate detail lines from scratch.

        Header matching (three layers so any exported file imports correctly):
          a) Exact match from _make_columns (plan names + year-prefixed amounts).
          b) Base DETAIL_COLUMNS fallback ('Segment 1', 'FY Amount', etc.).
          c) Year-pattern regex so any year-prefixed amount header is recognised.

        Validation rules:
          1. Segment columns matched by account.analytic.account.code.
             Account Code column matched by account.account.code.
             Non-empty code with no match -> row error.
             Empty cell for a Many2one -> field set to False (allowed).
          2. amt_minus_2 / amt_minus_1 always skipped on import.
          3. Completely blank rows silently skipped.
          4. Duplicate = same segment + account combination (amounts ignored).
             seen_sigs is pre-seeded from DB so file rows duplicating existing
             records are caught the same way as file-vs-file duplicates.
          5. Existing rows (identified by __row_id__): unchanged -> skip,
             changed -> update.
          6. ANY error -> abort, no records written, error Excel returned.
        """
        self.ensure_one()
        if not openpyxl:
            raise UserError(_('openpyxl library is required. Install with: pip install openpyxl'))
        if not self.file:
            raise UserError(_('Please upload an Excel file.'))

        year = self._get_year()
        columns = self._make_columns(year)

        # Build header lookup (exact + fallback)
        header_lookup = self._build_header_lookup(columns)

        # Load workbook
        try:
            wb = openpyxl.load_workbook(
                io.BytesIO(base64.b64decode(self.file)), data_only=True
            )
        except Exception as e:
            raise UserError(_('Could not read the Excel file: %s') % str(e))

        ws = wb.active

        raw_rows = []
        for row in ws.iter_rows(values_only=True):
            if not any(v is not None and str(v).strip() != '' for v in row):
                break
            raw_rows.append(list(row))

        if not raw_rows:
            raise UserError(_('The uploaded file is empty.'))

        # Map file headers -> column definitions (exact + fallback + year-pattern)
        file_header = [str(h).strip() if h is not None else '' for h in raw_rows[0]]
        col_map = self._map_file_headers(file_header, header_lookup)

        # Require Account Code column
        if not any(field == 'account_id' for _col_idx, (field, _cm, _sk) in col_map.items()):
            raise UserError(
                _('Required column "Account Code" not found in the uploaded file. '
                  'Please use the template downloaded via Export Template.')
            )

        # Pre-cache analytic account codes
        analytic_by_code = {}
        for rec in self.env['account.analytic.account'].search([]):
            if rec.code:
                analytic_by_code[rec.code.strip()] = rec.id

        seg_allowed_ids = {}
        for _hdr, f_name, f_comodel, f_skip in columns:
            if f_comodel == 'account.analytic.account' and not f_skip:
                seg_allowed_ids[f_name] = self._get_allowed_analytic_ids_for_segment(f_name)

        # Find the index of the __row_id__ column in the file
        row_id_col_idx = None
        for i, h in enumerate(file_header):
            if h == _ROW_ID_HEADER:
                row_id_col_idx = i
                break

        MONETARY_FIELDS = {'amt_minus_2', 'amt_minus_1', 'amt_current',
                           'amt_plus_1', 'amt_plus_2', 'arrears', 'surplus'}

        # ── Pre-seed seen_sigs from all existing DB records on this line ──────
        # This ensures any new row whose key-field combination matches an
        # existing DB record is caught immediately by the sig check — the same
        # way file-vs-file duplicates are caught — without a separate per-row
        # DB query.  Rows that carry a __row_id__ (exported existing rows) are
        # routed through the update path and never reach the sig check, so
        # pre-seeding does not block legitimate edits to existing records.
        seen_sigs = set()
        for existing_detail in self.planning_line_id.detail_line_ids:
            db_sig_vals = {}
            for _hdr, f_name, f_comodel, f_skip in columns:
                if f_skip or f_name in MONETARY_FIELDS:
                    continue
                db_val = getattr(existing_detail, f_name, False)
                if hasattr(db_val, 'id'):
                    db_val = db_val.id or False
                db_sig_vals[f_name] = db_val
            seen_sigs.add(frozenset(db_sig_vals.items()))

        # PASS 1: Validate all rows
        errors = []
        parsed_rows = []  # each entry: None (error/skip) | dict with '_mode' key

        for data_row_num, row in enumerate(raw_rows[1:], start=2):

            def cell(i, _row=row):
                return _row[i] if i < len(_row) else None

            # Blank row → skip silently (ignore the __row_id__ cell when checking)
            non_id_indices = [i for i in range(len(file_header)) if i != row_id_col_idx]
            if not any(
                    cell(i) is not None and str(cell(i)).strip() != ''
                    for i in non_id_indices
            ):
                continue

            # Read the DB id sentinel if present
            row_db_id = None
            if row_id_col_idx is not None:
                raw_id = cell(row_id_col_idx)
                if raw_id is not None and str(raw_id).strip() not in ('', 'False', '0'):
                    try:
                        row_db_id = int(float(str(raw_id).strip()))
                    except (ValueError, TypeError):
                        row_db_id = None

            row_errors = []
            vals = {}

            for col_idx, (field_name, comodel, skip) in col_map.items():
                if skip:
                    continue
                # __row_id__ column handled separately above
                if col_idx == row_id_col_idx:
                    continue

                raw = cell(col_idx)
                raw_str = str(raw).strip() if raw is not None else ''

                if comodel == 'account.analytic.account':
                    if not raw_str:
                        vals[field_name] = False
                    else:
                        rec_id = analytic_by_code.get(raw_str)
                        if rec_id is None:
                            row_errors.append(
                                _('\"%(col)s\": no analytic account with code \"%(code)s\".',
                                  col=file_header[col_idx], code=raw_str)
                            )
                        else:
                            # Check against allowed domain from get_views
                            allowed = seg_allowed_ids.get(field_name)
                            if allowed is None:
                                # Plan not in company allowed plans — segment invisible
                                row_errors.append(
                                    _('\"%(col)s\": this segment is not available '
                                      'for your company configuration.',
                                      col=file_header[col_idx])
                                )
                            elif rec_id not in allowed:
                                row_errors.append(
                                    _('\"%(col)s\": analytic account \"%(code)s\" '
                                      'is not in the allowed values for this segment '
                                      '(it may be blocked or outside your access).',
                                      col=file_header[col_idx], code=raw_str)
                                )
                            else:
                                vals[field_name] = rec_id

                elif comodel == 'account.account':
                    if not raw_str:
                        vals[field_name] = False
                    else:
                        acc = self.env['account.account'].with_context(
                            show_parent_account=True
                        ).search([('code', '=', raw_str)], limit=1)
                        if not acc:
                            row_errors.append(
                                _('\"Account Code\": no account found with code \"%(code)s\".',
                                  code=raw_str)
                            )
                        else:
                            vals[field_name] = acc.id

                else:
                    if raw is None or raw_str == '':
                        vals[field_name] = 0.0
                    else:
                        try:
                            vals[field_name] = float(raw)
                        except (ValueError, TypeError):
                            row_errors.append(
                                _('\"%(col)s\": expected a number, got \"%(val)s\".',
                                  col=file_header[col_idx], val=raw_str)
                            )

            if row_errors:
                errors.append({
                    'excel_row': data_row_num,
                    'row_data': row,
                    'error': ' | '.join(row_errors),
                })
                parsed_rows.append(None)
                continue

            # Fill missing segment fields with False
            for _hdr, f_name, f_comodel, f_skip in columns:
                if not f_skip and f_comodel == 'account.analytic.account' \
                        and f_name not in vals:
                    vals[f_name] = False

            # # ── Route: existing row (has __row_id__) ──────────────────────────
            # if row_db_id:
            #     existing = self.env['budget.planning.line.detail'].browse(row_db_id).exists()
            #     if not existing:
            #         # ID no longer in DB — fall through to new-row path below
            #         row_db_id = None
            #     else:
            #         # Compare every field to detect whether anything changed
            #         changed = False
            #         for k, v in vals.items():
            #             db_val = getattr(existing, k, None)
            #             if hasattr(db_val, 'id'):
            #                 db_val = db_val.id or False
            #             if k in MONETARY_FIELDS:
            #                 try:
            #                     if round(float(db_val or 0), 2) != round(float(v or 0), 2):
            #                         changed = True
            #                         break
            #                 except (TypeError, ValueError):
            #                     changed = True
            #                     break
            #             else:
            #                 if db_val != v:
            #                     changed = True
            #                     break
            #
            #         if not changed:
            #             # Identical to DB — skip silently, nothing to write
            #             parsed_rows.append(None)
            #             continue
            #
            #         # At least one field differs — update the existing record
            #         vals['_mode'] = 'update'
            #         vals['_db_id'] = row_db_id
            #         parsed_rows.append(vals)
            #         continue
            # ── Route: existing row (has __row_id__) ──────────────────────────
            # ── At least one segment must be present ──────────────────────────
            segment_fields = [
                f_name for _hdr, f_name, f_comodel, f_skip in columns
                if f_comodel == 'account.analytic.account' and not f_skip
            ]
            has_segment = any(vals.get(f) for f in segment_fields)
            has_account = bool(vals.get('account_id'))

            if not has_segment and not has_account:
                errors.append({
                    'excel_row': data_row_num,
                    'row_data': row,
                    'error': _('At least one segment and an account code are '
                               'required to import a row.'),
                })
                parsed_rows.append(None)
                continue

            if not has_segment:
                errors.append({
                    'excel_row': data_row_num,
                    'row_data': row,
                    'error': _('At least one segment field must have a value.'),
                })
                parsed_rows.append(None)
                continue

            if not has_account:
                errors.append({
                    'excel_row': data_row_num,
                    'row_data': row,
                    'error': _('Account code is required to import a row.'),
                })
                parsed_rows.append(None)
                continue

            if row_db_id:
                existing = self.env['budget.planning.line.detail'].browse(row_db_id).exists()
                if not existing:
                    # ID no longer in DB — fall through to new-row path below
                    row_db_id = None
                else:
                    # Build sig for this existing row to catch edits that
                    # collide with another row (file or DB) after editing
                    update_sig = frozenset(
                        (k, v) for k, v in vals.items()
                        if k not in MONETARY_FIELDS and not k.startswith('_')
                    )

                    # Remove the original DB sig so this row can replace itself
                    # (we seeded seen_sigs from DB — we must remove the old sig
                    # of THIS record so an unchanged-key edit isn't self-blocked)
                    orig_sig_vals = {}
                    for _hdr, f_name, f_comodel, f_skip in columns:
                        if f_skip or f_name in MONETARY_FIELDS:
                            continue
                        db_val = getattr(existing, f_name, False)
                        if hasattr(db_val, 'id'):
                            db_val = db_val.id or False
                        orig_sig_vals[f_name] = db_val
                    orig_sig = frozenset(orig_sig_vals.items())
                    seen_sigs.discard(orig_sig)

                    # Now check if the new key collides with anything else
                    if update_sig in seen_sigs:
                        errors.append({
                            'excel_row': data_row_num,
                            'row_data': row,
                            'error': _('Duplicate row \u2014 this segment and account '
                                       'combination already exists (either in this file '
                                       'or in the database).'),
                        })
                        parsed_rows.append(None)
                        # Re-add original sig since this row failed
                        seen_sigs.add(orig_sig)
                        continue

                    # Compare every field to detect whether anything changed
                    changed = False
                    for k, v in vals.items():
                        db_val = getattr(existing, k, None)
                        if hasattr(db_val, 'id'):
                            db_val = db_val.id or False
                        if k in MONETARY_FIELDS:
                            try:
                                if round(float(db_val or 0), 2) != round(float(v or 0), 2):
                                    changed = True
                                    break
                            except (TypeError, ValueError):
                                changed = True
                                break
                        else:
                            if db_val != v:
                                changed = True
                                break

                    if not changed:
                        # Identical to DB — skip silently, re-add orig sig
                        seen_sigs.add(orig_sig)
                        parsed_rows.append(None)
                        continue

                    # Changed and no collision — mark for update, register new sig
                    seen_sigs.add(update_sig)
                    vals['_mode'] = 'update'
                    vals['_db_id'] = row_db_id
                    parsed_rows.append(vals)
                    continue
            # ── New row path ──────────────────────────────────────────────────
            # Build the key signature (non-monetary, non-internal fields only).
            # seen_sigs was pre-seeded from the DB, so this single check catches
            # both file-vs-file duplicates AND file-vs-DB duplicates.
            sig = frozenset(
                (k, v) for k, v in vals.items()
                if k not in MONETARY_FIELDS and not k.startswith('_')
            )
            if sig in seen_sigs:
                errors.append({
                    'excel_row': data_row_num,
                    'row_data': row,
                    'error': _('Duplicate row \u2014 this segment and account '
                               'combination already exists (either in this file '
                               'or in the database).'),
                })
                parsed_rows.append(None)
                continue

            seen_sigs.add(sig)
            vals['_mode'] = 'create'
            parsed_rows.append(vals)

        # Any errors → produce error Excel, abort without writing anything
        if errors:
            error_data = self._generate_error_report(errors, file_header, raw_rows[1:])
            self.write({
                'error_count': len(errors),
                'error_file': error_data,
                'error_file_name': f'import_errors_line_{self.planning_line_id.id}.xlsx',
                'state': 'error',
            })
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'budget.planning.line.detail.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        # PASS 2: Write records
        created = updated = 0
        for vals in parsed_rows:
            if vals is None:
                continue
            mode = vals.pop('_mode', 'create')
            if mode == 'update':
                db_id = vals.pop('_db_id')
                self.env['budget.planning.line.detail'].browse(db_id).write(vals)
                updated += 1
            else:
                vals.pop('_db_id', None)
                vals['parent_line_id'] = self.planning_line_id.id
                self.env['budget.planning.line.detail'].create(vals)
                created += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Successful'),
                'message': _('%d record(s) created, %d record(s) updated.', created, updated),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    # -------------------------------------------------------------------------
    # Error report generator
    # -------------------------------------------------------------------------

    # def _generate_error_report(self, errors, file_header, data_rows):
    #     """
    #     Returns base64-encoded Excel showing ONLY error rows, one row per
    #     individual error message. If a single data row has multiple errors,
    #     it appears multiple times — once per error.
    #
    #     Columns: # | Account Code | Description | Row | Column | Invalid Value | Error
    #     """
    #     wb = openpyxl.Workbook()
    #     ws = wb.active
    #     ws.title = 'Validation Errors'
    #
    #     # ── Styles ────────────────────────────────────────────────────────────
    #     title_font = Font(bold=True, size=13, color='FFFFFF')
    #     title_fill = PatternFill(start_color='C00000', end_color='C00000', fill_type='solid')
    #     summary_font = Font(bold=True, size=11)
    #     hdr_font = Font(bold=True, size=11, color='FFFFFF')
    #     hdr_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    #     err_hdr_fill = PatternFill(start_color='C00000', end_color='C00000', fill_type='solid')
    #     error_fill = PatternFill(start_color='FFE0B2', end_color='FFE0B2', fill_type='solid')
    #     thin = Border(
    #         left=Side(style='thin', color='CCCCCC'),
    #         right=Side(style='thin', color='CCCCCC'),
    #         top=Side(style='thin', color='CCCCCC'),
    #         bottom=Side(style='thin', color='CCCCCC'),
    #     )
    #     center = Alignment(horizontal='center', vertical='center')
    #     left_aln = Alignment(horizontal='left', vertical='center')
    #
    #     # ── Resolve account_id col index and description col index in file ────
    #     # We need "Account Code" and a description-like column to populate the
    #     # structured columns. Find them by header name (case-insensitive).
    #     acc_col_idx = None  # 0-based index in file_header for the account code
    #     desc_col_idx = None  # 0-based index for a description / name column
    #
    #     for i, h in enumerate(file_header):
    #         hl = h.lower().strip()
    #         if hl == 'account code':
    #             acc_col_idx = i
    #         elif hl in ('description', 'account name', 'name'):
    #             desc_col_idx = i
    #
    #     # ── Parse individual errors from the combined ' | ' strings ──────────
    #     # Each entry in `errors` has: excel_row, row_data, error (pipe-joined string)
    #     # Expand into one record per individual error message.
    #     expanded = []  # list of dicts: {seq, code, description, excel_row, column, invalid_value, message}
    #
    #     seq = 0
    #     for err in errors:
    #         row_data = err.get('row_data') or []
    #         excel_row = err['excel_row']
    #
    #         # Account code value from the data row
    #         code_val = ''
    #         if acc_col_idx is not None and acc_col_idx < len(row_data):
    #             code_val = str(row_data[acc_col_idx] or '').strip()
    #
    #         # Description value from the data row
    #         desc_val = ''
    #         if desc_col_idx is not None and desc_col_idx < len(row_data):
    #             desc_val = str(row_data[desc_col_idx] or '').strip()
    #
    #         # Split the combined error string back into individual messages
    #         raw_messages = [m.strip() for m in err['error'].split(' | ') if m.strip()]
    #
    #         for msg in raw_messages:
    #             seq += 1
    #
    #             import re
    #             col_name = ''
    #             invalid_val = ''
    #             clean_msg = msg
    #
    #             # ── Pattern 1: '"ColumnName": expected a number, got "value".' ──
    #             m = re.match(
    #                 r'^"([^"]+)":\s*expected a number,\s*got "([^"]*)"\.?$',
    #                 msg, re.IGNORECASE
    #             )
    #             if m:
    #                 col_name = m.group(1)
    #                 invalid_val = m.group(2)
    #                 clean_msg = f'Invalid value (expected a number)'
    #
    #             # ── Pattern 2: '"ColumnName": no analytic account with code "X".' ──
    #             if not col_name:
    #                 m = re.match(
    #                     r'^"([^"]+)":\s*no analytic account with code "([^"]*)"\.?$',
    #                     msg, re.IGNORECASE
    #                 )
    #                 if m:
    #                     col_name = m.group(1)
    #                     invalid_val = m.group(2)
    #                     clean_msg = f'No analytic account found with this code'
    #
    #             # ── Pattern 3: '"Account Code": no account found with code "X".' ──
    #             if not col_name:
    #                 m = re.match(
    #                     r'^"([^"]+)":\s*no account found with code "([^"]*)"\.?$',
    #                     msg, re.IGNORECASE
    #                 )
    #                 if m:
    #                     col_name = m.group(1)
    #                     invalid_val = m.group(2)
    #                     clean_msg = f'No account found with this code'
    #
    #             # ── Pattern 4: '"ColumnName": is locked for existing rows ...' ──
    #             if not col_name:
    #                 m = re.match(
    #                     r'^"([^"]+)":\s*is locked.*expected "([^"]*)",\s*got "([^"]*)"',
    #                     msg, re.IGNORECASE
    #                 )
    #                 if m:
    #                     col_name = m.group(1)
    #                     invalid_val = m.group(3)
    #                     clean_msg = f'Locked cell modified (expected "{m.group(2)}")'
    #             # Pattern 5: Duplicate row (no column / value — row-level error)
    #             if not col_name:
    #                 m = re.match(r'^Duplicate\s+row', msg, re.IGNORECASE)
    #                 if m:
    #                     col_name = '\u2014'
    #                     invalid_val = '\u2014'
    #                     clean_msg = 'Duplicate row \u2014 another row has the same segment and account combination'
    #
    #             # ── Fallback: generic "Column": prefix extraction ─────────────────
    #             if not col_name:
    #                 m = re.match(r'^"([^"]+)"[:\s]', msg)
    #                 if m:
    #                     col_name = m.group(1)
    #                 # Only rewrite clean_msg if it hasn't been set by a pattern above
    #                 fallback_msg = re.sub(r'^"[^"]+":\s*', '', msg).strip()
    #                 if fallback_msg:
    #                     clean_msg = fallback_msg[0].upper() + fallback_msg[1:]
    #
    #             expanded.append({
    #                 'seq': seq,
    #                 # 'code': code_val,
    #                 # 'description': desc_val,
    #                 'excel_row': excel_row,
    #                 'column': col_name,
    #                 'invalid_value': invalid_val,
    #                 'message': clean_msg,
    #             })
    #
    #     total_errors = len(expanded)
    #
    #     # ── Title row ─────────────────────────────────────────────────────────
    #     REPORT_COLS = 7
    #     ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=REPORT_COLS)
    #     tc = ws.cell(row=1, column=1,
    #                  value=f'Import Validation Errors \u2014 '
    #                        f'{self.planning_line_id.planning_id.name or ""}')
    #     tc.font = title_font
    #     tc.fill = title_fill
    #     tc.alignment = Alignment(horizontal='center', vertical='center')
    #     ws.row_dimensions[1].height = 28
    #
    #     # ── Summary row ───────────────────────────────────────────────────────
    #     ws.cell(row=3, column=1, value='Total Errors:').font = summary_font
    #     ec = ws.cell(row=3, column=2, value=total_errors)
    #     ec.font = Font(bold=True, size=11, color='C00000')
    #
    #     # ── Header row (row 5) ────────────────────────────────────────────────
    #     report_headers = ['#', 'Code', 'Description', 'Row', 'Column', 'Invalid Value', 'Error']
    #     report_fills = [hdr_fill, hdr_fill, hdr_fill, hdr_fill,
    #                     hdr_fill, hdr_fill, err_hdr_fill]
    #
    #     for col_idx, (h, fill) in enumerate(zip(report_headers, report_fills), 1):
    #         cell = ws.cell(row=5, column=col_idx, value=h)
    #         cell.font = hdr_font
    #         cell.fill = fill
    #         cell.alignment = center
    #         cell.border = thin
    #     ws.row_dimensions[5].height = 20
    #
    #     # ── Error rows ────────────────────────────────────────────────────────
    #     for sheet_row, rec in enumerate(expanded, start=6):
    #         row_vals = [
    #             rec['seq'],
    #             rec['code'],
    #             rec['description'],
    #             rec['excel_row'],
    #             rec['column'],
    #             rec['invalid_value'],
    #             rec['message'],
    #         ]
    #         for col_idx, val in enumerate(row_vals, 1):
    #             cell = ws.cell(row=sheet_row, column=col_idx, value=val)
    #             cell.border = thin
    #             cell.fill = error_fill
    #             cell.font = Font(name='Arial', size=10,
    #                              color='8B0000' if col_idx == REPORT_COLS else '000000',
    #                              bold=(col_idx == REPORT_COLS))
    #             cell.alignment = center if col_idx in (1, 4) else left_aln
    #
    #     # ── Column widths ─────────────────────────────────────────────────────
    #     col_widths = [6, 18, 30, 8, 24, 20, 55]
    #     for col_idx, width in enumerate(col_widths, 1):
    #         ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width
    #
    #     # ── Auto-filter + freeze ──────────────────────────────────────────────
    #     last_data_row = 5 + total_errors
    #     ws.auto_filter.ref = (
    #         f'A5:{openpyxl.utils.get_column_letter(REPORT_COLS)}{last_data_row}'
    #     )
    #     ws.freeze_panes = 'A6'
    #
    #     out = io.BytesIO()
    #     wb.save(out)
    #     return base64.b64encode(out.getvalue())

    def _generate_error_report(self, errors, file_header, data_rows):
        """
        Returns base64-encoded Excel showing ONLY error rows, one row per
        individual error message. If a single data row has multiple errors,
        it appears multiple times — once per error.

        Columns: # | Row | Column | Invalid Value | Error
        """
        import re

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Validation Errors'

        # ── Styles ────────────────────────────────────────────────────────────
        title_font   = Font(bold=True, size=13, color='FFFFFF')
        title_fill   = PatternFill(start_color='C00000', end_color='C00000', fill_type='solid')
        summary_font = Font(bold=True, size=11)
        hdr_font     = Font(bold=True, size=11, color='FFFFFF')
        hdr_fill     = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        err_hdr_fill = PatternFill(start_color='C00000', end_color='C00000', fill_type='solid')
        error_fill   = PatternFill(start_color='FFE0B2', end_color='FFE0B2', fill_type='solid')
        thin = Border(
            left=Side(style='thin',   color='CCCCCC'),
            right=Side(style='thin',  color='CCCCCC'),
            top=Side(style='thin',    color='CCCCCC'),
            bottom=Side(style='thin', color='CCCCCC'),
        )
        center   = Alignment(horizontal='center', vertical='center')
        left_aln = Alignment(horizontal='left',   vertical='center')

        # ── Error message parser ──────────────────────────────────────────────
        def _parse_error_msg(msg):
            """Return (col_name, invalid_val, clean_msg) for one error string."""

            # Pattern 1: '"ColumnName": expected a number, got "value".'
            m = re.match(
                r'^"([^"]+)":\s*expected a number,\s*got "([^"]*)"\.?$',
                msg, re.IGNORECASE
            )
            if m:
                return m.group(1), m.group(2), 'Invalid value (expected a number)'

            # Pattern 2: '"ColumnName": no analytic account with code "X".'
            m = re.match(
                r'^"([^"]+)":\s*no analytic account with code "([^"]*)"\.?$',
                msg, re.IGNORECASE
            )
            if m:
                return m.group(1), m.group(2), 'No analytic account found with this code'

            # Pattern 3: '"ColumnName": no account found with code "X".'
            m = re.match(
                r'^"([^"]+)":\s*no account found with code "([^"]*)"\.?$',
                msg, re.IGNORECASE
            )
            if m:
                return m.group(1), m.group(2), 'No account found with this code'

            # Pattern 4: '"ColumnName": analytic account outside allowed domain
            m = re.match(
                r'^"([^"]+)":\s*analytic account "([^"]*)" is not in the allowed values',
                msg, re.IGNORECASE
            )
            if m:
                return m.group(1), m.group(2), 'Value not in allowed domain for this segment'

            # Pattern 5: '"ColumnName": segment not available for company
            m = re.match(
                r'^"([^"]+)":\s*this segment is not available',
                msg, re.IGNORECASE
            )
            if m:
                return m.group(1), '—', 'Segment not available for your company configuration'

            # Pattern 6: Duplicate row — extract duplicate row number if present
            # e.g. "Duplicate row — this row is a duplicate of row 2"
            m = re.match(r'^Duplicate\s+row[^0-9]*(\d+)?', msg, re.IGNORECASE)
            if m:
                dup_ref = f'Row {m.group(1)}' if m.group(1) else '—'
                return 'Entire Row', dup_ref, 'Duplicate row detected'

            # Pattern 7: at least one segment required
            # Pattern 7: both segment and account missing
            if re.match(r'^At least one segment and an account', msg, re.IGNORECASE):
                return '', '', msg

            # Pattern 8: segment missing
            if re.match(r'^At least one segment field', msg, re.IGNORECASE):
                return '', '', msg

            # Pattern 9: account missing
            if re.match(r'^Account code is required', msg, re.IGNORECASE):
                return '', '', msg

            # Pattern 8: Generic '"ColumnName": some message "value"' — extract quoted value
            m = re.match(r'^"([^"]+)":\s*(.*)"([^"]+)"\.?$', msg, re.IGNORECASE)
            if m:
                col_name = m.group(1)
                invalid_val = m.group(3)
                clean_msg = (m.group(2).strip().rstrip(',') or msg).capitalize()
                return col_name, invalid_val, clean_msg

            # Fallback: generic '"Column": ...' prefix
            col_name = ''
            m = re.match(r'^"([^"]+)"[:\s]', msg)
            if m:
                col_name = m.group(1)
            fallback = re.sub(r'^"[^"]+":\s*', '', msg).strip()
            clean_msg = (fallback[0].upper() + fallback[1:]) if fallback else msg
            return col_name or '—', '—', clean_msg

        # ── Build expanded list: one entry per individual error message ───────
        expanded = []
        seq = 0
        for err in errors:
            excel_row = err.get('excel_row', '')
            raw_error    = err.get('error', '') or ''
            raw_messages = [m.strip() for m in raw_error.split(' | ') if m.strip()]
            if not raw_messages:
                raw_messages = [raw_error or 'Unknown error']

            for msg in raw_messages:
                seq += 1
                col_name, invalid_val, clean_msg = _parse_error_msg(msg)
                expanded.append({
                    'seq':           seq,
                    'excel_row':     excel_row,
                    'column':        col_name,
                    'invalid_value': invalid_val,
                    'message':       clean_msg,
                })

        total_errors = len(expanded)

        # ── Title row ─────────────────────────────────────────────────────────
        REPORT_COLS = 5
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=REPORT_COLS)
        tc = ws.cell(row=1, column=1,
                     value=f'Import Validation Errors \u2014 '
                           f'{self.planning_line_id.planning_id.name or ""}')
        tc.font      = title_font
        tc.fill      = title_fill
        tc.alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[1].height = 28

        # ── Summary row ───────────────────────────────────────────────────────
        ws.cell(row=3, column=1, value='Total Errors:').font = summary_font
        ec = ws.cell(row=3, column=2, value=total_errors)
        ec.font = Font(bold=True, size=11, color='C00000')

        # ── Header row (row 5) ────────────────────────────────────────────────
        report_headers = ['#', 'Row', 'Column', 'Invalid Value', 'Error']
        report_fills   = [hdr_fill, hdr_fill, hdr_fill, hdr_fill, err_hdr_fill]
        for col_idx, (h, fill) in enumerate(zip(report_headers, report_fills), 1):
            cell           = ws.cell(row=5, column=col_idx, value=h)
            cell.font      = hdr_font
            cell.fill      = fill
            cell.alignment = center
            cell.border    = thin
        ws.row_dimensions[5].height = 20

        # ── Error rows ────────────────────────────────────────────────────────
        for sheet_row, rec in enumerate(expanded, start=6):
            row_vals = [
                rec['seq'],
                rec['excel_row'],
                rec['column'],
                rec['invalid_value'],
                rec['message'],
            ]
            for col_idx, val in enumerate(row_vals, 1):
                cell           = ws.cell(row=sheet_row, column=col_idx, value=val)
                cell.border    = thin
                cell.fill      = error_fill
                cell.font      = Font(
                    name='Arial', size=10,
                    color='8B0000' if col_idx == REPORT_COLS else '000000',
                    bold=(col_idx == REPORT_COLS),
                )
                cell.alignment = center if col_idx in (1, 2) else left_aln

        # ── Column widths ─────────────────────────────────────────────────────
        col_widths = [6, 8, 28, 22, 65]
        for col_idx, width in enumerate(col_widths, 1):
            ws.column_dimensions[
                openpyxl.utils.get_column_letter(col_idx)
            ].width = width

        # ── Auto-filter + freeze ──────────────────────────────────────────────
        last_data_row = 5 + total_errors
        ws.auto_filter.ref = (
            f'A5:{openpyxl.utils.get_column_letter(REPORT_COLS)}{last_data_row}'
        )
        ws.freeze_panes = 'A6'

        out = io.BytesIO()
        wb.save(out)
        return base64.b64encode(out.getvalue())
    # -------------------------------------------------------------------------
    # Re-upload
    # -------------------------------------------------------------------------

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
            'res_model': 'budget.planning.line.detail.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

