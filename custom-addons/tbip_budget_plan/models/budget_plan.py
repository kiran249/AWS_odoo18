import re

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class BudgetPlan(models.Model):
    _name = 'budget.plan'
    _description = 'Budget Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin']
    _order = 'name desc'

    name = fields.Char(
        string='Name',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    from_fiscal_year_id = fields.Many2one(
        comodel_name='account.fiscal.year',
        string='Fiscal Year From',
        required=True,
        tracking=True,
    )
    to_fiscal_year = fields.Char(
        string='To',
        required=True,
        tracking=True,
        help='End year (4 digits, e.g. 2030). Must start with 20.',
    )
    budget_plan_type_id = fields.Many2one(
        comodel_name='budget.plan.type',
        string='Type',
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    description = fields.Text(string='Description')
    is_locked = fields.Boolean(
        string='Locked',
        default=False,
        tracking=True,
        help='When locked, the budget matrix cannot be edited.',
    )
    matrix_data = fields.Json(
        string='Budget Matrix Data',
        default=dict,
        copy=False,
    )

    active = fields.Boolean(
        string='Active',
        default=True,
        tracking=True,
    )

    budget_content = fields.Html(string='Budget Plan Content', sanitize=False, copy=False)

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
    ], 'Status', default='draft', index=True, copy=False)

    has_stale_refs = fields.Boolean(
        string='Has Stale Refs',
        compute='_compute_has_stale_refs',
        store=False,
    )

    matrix_display_format = fields.Selection(
        selection=[
            ('default', 'Default'),
            ('k', 'In K (Thousands)'),
            ('m', 'In M (Millions)'),
            ('b', 'In B (Billions)'),
        ],
        string='Display Format',
        default='default',
        copy=False,
        help='Monetary display scale applied to the budget matrix cells. '
             'Synced with the matrix format dropdown.',
    )

    @api.depends('matrix_data')
    def _compute_has_stale_refs(self):
        for rec in self:
            rec.has_stale_refs = rec._purge_stale_matrix_refs()

    @api.constrains('from_fiscal_year_id', 'to_fiscal_year')
    def _check_fiscal_year_span(self):
        """Plan period must span exactly 5 years (inclusive)."""
        REQUIRED_YEARS = 5
        for rec in self:
            if not rec.from_fiscal_year_id or not rec.to_fiscal_year:
                continue
            try:
                from_year = rec.from_fiscal_year_id.date_from.year
                to_year = int(rec.to_fiscal_year)
            except (ValueError, TypeError, AttributeError):
                continue
            span = to_year - from_year + 1
            if span != REQUIRED_YEARS:
                raise ValidationError(
                    _('Plan period must be exactly %s years '
                      '(currently %s year(s): %s to %s).',
                      REQUIRED_YEARS,
                      span,
                      from_year,
                      rec.to_fiscal_year)
                )

    def _purge_stale_matrix_refs(self):
        """Detect and purge stale row/column refs from matrix_data.
        Returns True if anything was purged.
        """
        self.ensure_one()
        md = self.matrix_data
        if not (md and isinstance(md, dict)):
            return False
        rows = md.get('rows') or []
        columns = md.get('columns') or []
        row_ids = [r['id'] for r in rows if r.get('id')]
        col_ids = [c['id'] for c in columns if c.get('id')]
        alive_rows = set(
            self.env['budget.row.item'].browse(row_ids).exists().ids
        )
        alive_cols = set(
            self.env['budget.column'].browse(col_ids).exists().ids
        )
        if (len(alive_rows) == len(row_ids)
                and len(alive_cols) == len(col_ids)):
            return False

        import json
        cleaned = json.loads(json.dumps(md))
        cleaned['rows'] = [
            r for r in cleaned.get('rows', [])
            if r.get('id') in alive_rows
        ]
        for r in cleaned['rows']:
            if r.get('children'):
                r['children'] = [
                    cid for cid in r['children'] if cid in alive_rows
                ]
        cleaned['columns'] = [
            c for c in cleaned.get('columns', [])
            if c.get('id') in alive_cols
        ]
        new_vals = {}
        for rk, cols in (cleaned.get('values') or {}).items():
            if not rk.isdigit() or int(rk) not in alive_rows:
                continue
            new_vals[rk] = {
                ck: v for ck, v in cols.items()
                if ck.isdigit() and int(ck) in alive_cols
            }
        cleaned['values'] = new_vals

        # Raw SQL + cache invalidation avoids re-triggering this compute.
        self.env.cr.execute(
            "UPDATE budget_plan SET matrix_data = %s WHERE id = %s",
            [json.dumps(cleaned), self.id],
        )
        self.invalidate_recordset(['matrix_data'])
        return True

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.plan'

    # ---- Onchange ----

    @api.onchange('budget_plan_type_id')
    def _onchange_budget_plan_type_id(self):
        """Regenerate matrix structure from budget type."""
        if not self.budget_plan_type_id:
            self.matrix_data = {}
            return
        btype = self.budget_plan_type_id
        if not btype.row_item_ids or not btype.column_ids:
            self.matrix_data = {}
            return
        self.matrix_data = self._build_matrix_data(btype)

    @api.onchange('from_fiscal_year_id', 'to_fiscal_year')
    def _onchange_fiscal_years(self):
        """Rename column headers based on selected fiscal years."""
        if not self.matrix_data or not self.budget_plan_type_id:
            return
        self.matrix_data = self._apply_fiscal_year_labels(self.matrix_data)

    # ---- Actions ----

    def action_regenerate_matrix(self):
        """Button to regenerate matrix from budget type."""
        for rec in self:
            if not rec.budget_plan_type_id:
                raise ValidationError(
                    _('Please select a Budget Type first.')
                )
            btype = rec.budget_plan_type_id
            if not btype.row_item_ids or not btype.column_ids:
                raise ValidationError(
                    _('Budget Type "%s" has no row items or '
                      'columns configured.', btype.name)
                )
            rec.matrix_data = self._build_matrix_data(btype)

    # ---- Matrix builder ----

    def _get_year_range(self):
        """Get list of year strings from from_fiscal_year to to_fiscal_year.
        Example: from=2027, to=2030 -> ['2027', '2028', '2029', '2030']
        """
        if not self.from_fiscal_year_id or not self.to_fiscal_year:
            return []
        try:
            from_year = self.from_fiscal_year_id.date_from.year
            to_year = int(self.to_fiscal_year)
        except (ValueError, TypeError, AttributeError):
            return []
        if to_year < from_year:
            return []
        return [str(y) for y in range(from_year, to_year + 1)]

    def _apply_fiscal_year_labels(self, matrix_data):
        """Rename first N column display_names to year + column name."""
        if not matrix_data or not matrix_data.get('columns'):
            return matrix_data
        year_names = self._get_year_range()
        if not year_names:
            return matrix_data
        import json
        updated = json.loads(json.dumps(matrix_data))
        for i, col in enumerate(updated['columns']):
            if i < len(year_names):
                # Append year to column name: "2027 - Y1"
                # col['display_name'] = f"{year_names[i]}"
                if col['name']:
                    col['display_name'] = f"{year_names[i]} - {col['name']}"
                else:
                    col['display_name'] = f"{year_names[i]}"

            else:
                # Columns beyond the year range keep original name
                # but append " - Projected" or just use original
                col['display_name'] = col['name']
        return updated

    def _build_matrix_data(self, btype):
        """Build the JSON matrix structure from a budget type."""
        columns = btype.column_ids.sorted('sequence')
        all_rows = btype.row_item_ids.sorted('sequence')

        def build_flat_rows(parent_id=False):
            result = []
            children = all_rows.filtered(
                lambda r: r.parent_id.id == parent_id
            )
            for row in children:
                node = {
                    'id': row.id,
                    'code': row.code or '',
                    'name': row.name,
                    'level': row.level,
                    'is_computed': row.is_computed,
                    'formula': row.formula or '',
                    'row_color': row.row_color or '',
                    'text_style': row.text_style or 'normal',
                    'children': row.child_ids.sorted('sequence').ids,
                }
                result.append(node)
                result.extend(build_flat_rows(row.id))
            return result

        flat_rows = build_flat_rows()

        existing_values = {}
        if self.matrix_data and isinstance(self.matrix_data, dict):
            existing_values = self.matrix_data.get('values', {})

        values = {}
        for row in flat_rows:
            if row['is_computed'] or row['formula']:
                continue
            row_key = str(row['id'])
            values[row_key] = {}
            for col in columns:
                col_key = str(col.id)
                old_val = (existing_values.get(row_key, {})
                           .get(col_key, 0.0))
                values[row_key][col_key] = old_val

        result = {
            'rows': flat_rows,
            'columns': [
                {
                    'id': c.id,
                    'code': c.code or c.name,
                    'name': c.name,
                    'display_name': c.name,
                }
                for c in columns
            ],
            'values': values,
        }
        return self._apply_fiscal_year_labels(result)

    # ---- CRUD ----

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                btype_id = vals.get('budget_plan_type_id')
                if btype_id:
                    btype = self.env['budget.plan.type'].browse(btype_id)
                    if btype.sequence_id:
                        vals['name'] = btype.sequence_id.next_by_id()
        return super().create(vals_list)
    

    def read(self, fields=None, load='_classic_read'):
        records = super().read(fields, load)
        if records and (not fields or 'matrix_data' in fields):
            self._overlay_translated_row_names(records)
        return records

    def _overlay_translated_row_names(self, records):
        """Refresh translatable row names in cached matrix_data at read time
        so the matrix follows the user's current language without a rebuild."""
        row_ids = set()
        for data in records:
            md = data.get('matrix_data')
            if isinstance(md, dict) and md.get('rows'):
                row_ids.update(r['id'] for r in md['rows'] if r.get('id'))
        if not row_ids:
            return
        name_by_id = {
            r.id: r.name
            for r in self.env['budget.row.item'].browse(list(row_ids)).exists()
        }
        for data in records:
            md = data.get('matrix_data')
            if not (isinstance(md, dict) and md.get('rows')):
                continue
            new_rows = [
                dict(r, name=name_by_id.get(r.get('id'), r.get('name')))
                for r in md['rows']
            ]
            data['matrix_data'] = dict(md, rows=new_rows)

    # ---- Constraints ----

    @api.constrains('to_fiscal_year')
    def _check_to_fiscal_year_format(self):
        """Validate to_fiscal_year is a 4-digit year starting with 20."""
        for rec in self:
            if not rec.to_fiscal_year:
                continue
            val = rec.to_fiscal_year.strip()
            if not re.match(r'^20\d{2}$', val):
                raise ValidationError(
                    _('To Fiscal Year must be a 4-digit year '
                      'starting with "20" (e.g. 2027, 2030).')
                )

    @api.constrains('from_fiscal_year_id', 'to_fiscal_year')
    def _check_fiscal_year_range(self):
        for rec in self:
            if not rec.from_fiscal_year_id or not rec.to_fiscal_year:
                continue
            try:
                from_year = rec.from_fiscal_year_id.date_from.year
                to_year = int(rec.to_fiscal_year)
            except (ValueError, TypeError):
                continue
            if to_year < from_year:
                raise ValidationError(
                    _('To Fiscal Year (%s) cannot be before '
                      'From Fiscal Year (%s).',
                      rec.to_fiscal_year,
                      rec.from_fiscal_year_id.name)
                )

    @api.constrains(
        'from_fiscal_year_id', 'to_fiscal_year',
        'budget_plan_type_id', 'company_id',
    )
    def _check_fiscal_year_overlap(self):
        """Prevent overlapping fiscal year ranges within the same
        budget type and company."""
        for rec in self:
            if not (rec.from_fiscal_year_id and rec.to_fiscal_year
                    and rec.budget_plan_type_id):
                continue
            try:
                from_year = rec.from_fiscal_year_id.date_from.year
                to_year = int(rec.to_fiscal_year)
            except (ValueError, TypeError):
                continue

            overlapping = self.search([
                ('id', '!=', rec.id),
                ('budget_plan_type_id', '=', rec.budget_plan_type_id.id),
                ('company_id', '=', rec.company_id.id),
            ])
            for other in overlapping:
                try:
                    other_from = other.from_fiscal_year_id.date_from.year
                    other_to = int(other.to_fiscal_year)
                except (ValueError, TypeError, AttributeError):
                    continue
                # Overlap: from1 <= to2 AND from2 <= to1
                if from_year <= other_to and other_from <= to_year:
                    overlap_start = max(from_year, other_from)
                    overlap_end = min(to_year, other_to)
                    overlap_years = ', '.join(
                        str(y) for y in range(overlap_start, overlap_end + 1)
                    )
                    raise ValidationError(
                        _('Fiscal year overlap detected! '
                          'The year(s) %s are already covered by '
                          'budget plan "%s" (%s to %s) for the same '
                          'budget type "%s".',
                          overlap_years,
                          other.name,
                          other.from_fiscal_year_id.name,
                          other.to_fiscal_year,
                          rec.budget_plan_type_id.name)
                    )

    # ---- Excel template / import ----

    def action_download_template(self):
        """Generate and download an Excel template matching the matrix."""
        self.ensure_one()
        import base64
        import io
        try:
            import openpyxl
            from openpyxl.styles import (
                Font, PatternFill, Alignment, Border, Side,
            )
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                  'Install it with: pip install openpyxl')
            )

        matrix = self.matrix_data
        if not matrix or not matrix.get('rows') or not matrix.get('columns'):
            raise ValidationError(
                _('Please generate the matrix first.')
            )

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = '5Y Plan'

        TITLE_ROW = 1
        HEADER_ROW = 2
        DATA_START_ROW = 3

        rows = matrix['rows']
        columns = matrix['columns']
        values = matrix.get('values', {})

        # Styles
        header_font = Font(bold=True, color='FFFFFF', size=11)
        header_fill = PatternFill(
            start_color='4472C4', end_color='4472C4', fill_type='solid'
        )
        computed_font = Font(bold=True, color='2C5F2C')
        computed_fill = PatternFill(
            start_color='E2EFDA', end_color='E2EFDA', fill_type='solid'
        )
        # Editable cell highlight — light yellow background
        editable_fill = PatternFill(
            start_color='FFFDE7', end_color='FFFDE7', fill_type='solid'
        )
        thin_border = Border(
            left=Side(style='thin', color='D0D0D0'),
            right=Side(style='thin', color='D0D0D0'),
            top=Side(style='thin', color='D0D0D0'),
            bottom=Side(style='thin', color='D0D0D0'),
        )
        note_font = Font(italic=True, color='666666', size=10)
        legend_font = Font(bold=True, color='4472C4', size=10)
        title_font = Font(bold=True, size=14, color='1F3864')

        # Header row
        headers = ['Code', 'Description'] + [
            c.get('display_name', c['code']) for c in columns
        ]

        # Title row (merged across all columns)
        ws.merge_cells(
            start_row=TITLE_ROW, start_column=1,
            end_row=TITLE_ROW, end_column=len(headers),
        )
        title_cell = ws.cell(row=TITLE_ROW, column=1, value='5-Year Budget Plan')
        title_cell.font = title_font
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[TITLE_ROW].height = 24

        # Header row
        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=HEADER_ROW, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')

        # Data rows
        for row_idx, row in enumerate(rows, DATA_START_ROW):
            rk = str(row['id'])
            is_comp = row.get('is_computed', False) or row.get('formula')

            code_cell = ws.cell(row=row_idx, column=1, value=row['code'])
            indent = '  ' * row.get('level', 0)
            desc_cell = ws.cell(
                row=row_idx, column=2,
                value=f"{indent}{row['name']}"
            )

            if is_comp:
                code_cell.font = computed_font
                code_cell.fill = computed_fill
                desc_cell.font = computed_font
                desc_cell.fill = computed_fill

            for col_offset, col in enumerate(columns):
                ck = str(col['id'])
                val = values.get(rk, {}).get(ck, 0.0)
                val_cell = ws.cell(
                    row=row_idx, column=3 + col_offset, value=val
                )
                val_cell.number_format = '#,##0.00'
                val_cell.alignment = Alignment(horizontal='right')
                val_cell.border = thin_border
                if is_comp:
                    val_cell.font = computed_font
                    val_cell.fill = computed_fill
                else:
                    # Highlight editable cells
                    val_cell.fill = editable_fill

        # --- Instruction note after data ---
        last_data_row = len(rows) + HEADER_ROW # +1 for header
        note_row = last_data_row + 2  # Leave one blank row

        # Legend row
        legend_cell = ws.cell(
            row=note_row, column=1,
            value='INSTRUCTIONS:'
        )
        legend_cell.font = legend_font

        # Instruction lines
        instructions = [
            'Please enter numeric values only in the highlighted (yellow) cells.',
            'Green cells are auto-calculated (totals/formulas) — do not modify them.',
            'Row codes in column A must not be changed.',
            'Only numeric values are accepted. Text or special characters will cause import errors.',
        ]
        for i, instruction in enumerate(instructions):
            cell = ws.cell(
                row=note_row + 1 + i, column=1,
                value=f'  • {instruction}'
            )
            cell.font = note_font

        # Color legend
        legend_row = note_row + len(instructions) + 2
        sample_editable = ws.cell(
            row=legend_row, column=1, value='  Editable cell'
        )
        sample_editable.fill = editable_fill
        sample_editable.font = note_font

        sample_computed = ws.cell(
            row=legend_row + 1, column=1,
            value='  Computed cell (do not edit)'
        )
        sample_computed.fill = computed_fill
        sample_computed.font = note_font

        # --- Cell Protection ---
        from openpyxl.styles import Protection
        unlocked = Protection(locked=False)
        locked = Protection(locked=True)

        # Lock title + header cells
        for r in (TITLE_ROW, HEADER_ROW):
            for col_idx in range(1, len(headers) + 1):
                ws.cell(row=r, column=col_idx).protection = locked

        # Lock/unlock data cells
        for row_idx, row in enumerate(rows, DATA_START_ROW):
            is_comp = row.get('is_computed', False) or row.get('formula')
            # Code and Description columns always locked
            ws.cell(row=row_idx, column=1).protection = locked
            ws.cell(row=row_idx, column=2).protection = locked
            # Value cells: lock computed, unlock editable
            for col_offset in range(len(columns)):
                val_cell = ws.cell(row=row_idx, column=3 + col_offset)
                val_cell.protection = locked if is_comp else unlocked

        # Lock instruction rows
        for r in range(last_data_row + 2, legend_row + 3):
            for c in range(1, len(headers) + 1):
                ws.cell(row=r, column=c).protection = locked

        # Enable sheet protection (no password — user can unprotect)
        ws.protection.sheet = True
        ws.protection.formatCells = False
        ws.protection.formatColumns = False
        ws.protection.formatRows = False

        # Column widths
        ws.column_dimensions['A'].width = 10
        ws.column_dimensions['B'].width = 35
        for i in range(len(columns)):
            col_letter = openpyxl.utils.get_column_letter(3 + i)
            ws.column_dimensions[col_letter].width = 18

        output = io.BytesIO()
        wb.save(output)
        file_data = base64.b64encode(output.getvalue())

        filename = f"budget_template_{self.name}.xlsx"
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': file_data,
            'mimetype': 'application/vnd.openxmlformats-'
                        'officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    def action_open_import_wizard(self):
        """Open the Excel import wizard."""
        self.ensure_one()
        if not self.matrix_data or not self.matrix_data.get('rows'):
            raise ValidationError(
                _('Please generate the matrix first before importing.')
            )
        return {
            'name': _('Import Budget Data'),
            'type': 'ir.actions.act_window',
            'res_model': 'budget.plan.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_plan_id': self.id,
            },
        }
