from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import base64
import json
import io


class BudgetPreparationL2ImportWizard(models.TransientModel):
    _name = 'budget.preparation.l2.import.wizard'
    _description = 'Import L2 Budget Preparation Data'

    # =========================
    # FIELDS
    # =========================
    l1_id = fields.Many2one('budget.preparation.l1', required=True)

    year_type = fields.Selection([
        ('current', 'Current FY'),
        ('plus_1', 'FY + 1'),
        ('plus_2', 'FY + 2'),
    ], required=True)

    file = fields.Binary(required=True, string='Excel File')
    file_name = fields.Char()

    state = fields.Selection([
        ('upload', 'Upload'),
        ('error', 'Errors Found'),
    ], default='upload')

    error_count = fields.Integer(readonly=True)
    error_file = fields.Binary(readonly=True)
    error_file_name = fields.Char(readonly=True)

    display_name_l1 = fields.Char(string='Account', readonly=True)

    # Import mode: standard L2, DMFAS (debt-only), or Payroll (salary-only).
    import_mode = fields.Selection([
        ('standard', 'Standard'),
        ('dmfas', 'DMFAS'),
        ('payroll', 'Payroll'),
    ], default=lambda self: self.env.context.get('default_import_mode', 'standard'))

    # Back-compat with callers that still pass default_is_dmfas in context.
    is_dmfas = fields.Boolean(compute='_compute_is_dmfas', store=False)

    @api.depends('import_mode')
    def _compute_is_dmfas(self):
        for rec in self:
            rec.is_dmfas = (rec.import_mode == 'dmfas')


    display_year = fields.Char(
        string='Importing Year',
        compute='_compute_display_year',
    )

    @api.depends('year_type', 'l1_id')
    def _compute_display_year(self):
        for rec in self:
            year = rec._get_expected_year()
            if year:
                labels = {
                    'current': _('%s') % year,
                    'plus_1':  _('%s (FY+1)') % year,
                    'plus_2':  _('%s (FY+2)') % year,
                }
                rec.display_year = labels.get(rec.year_type, str(year))
            else:
                # Fallback to the old static label if no fiscal year is set
                rec.display_year = dict(
                    rec._fields['year_type']._description_selection(rec.env)
                ).get(rec.year_type, rec.year_type or '')

    # =========================
    # DEFAULTS
    # =========================
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context

        l1_id = ctx.get('default_l1_id')
        if l1_id:
            l1 = self.env['budget.preparation.l1'].browse(l1_id)
            account = l1.account_id.with_context(show_parent_account=True)
            res['display_name_l1'] = f"[{account.code}] {account.name}" if account else ''

        year_type = ctx.get('default_year_type')
        if year_type:
            res['year_type'] = year_type

        # Legacy context support: default_is_dmfas -> import_mode='dmfas'
        if ctx.get('default_is_dmfas') and not ctx.get('default_import_mode'):
            res['import_mode'] = 'dmfas'

        return res

    # =========================
    # HELPERS
    # =========================
    def _allowed_domains_ids(self):
        """Org ids and account ids allowed by the same domains the L2 list uses."""
        import ast
        L2 = self.env['budget.preparation.l2'].with_context(show_parent_account=True).sudo()
        tmp = L2.new({'budget_preparation_l1_id': self.l1_id.id})
        seg_domain = ast.literal_eval(tmp.segment1_domain or '[]')
        acc_domain = json.loads(tmp.account_domain or '[]')
        orgs = self.env['account.analytic.account'].sudo().search(seg_domain)
        accs = self.env['account.account'].with_context(show_parent_account=True).sudo().search(acc_domain)
        return set(orgs.ids), set(accs.ids)
    
    def _get_record_label(self):
        l1 = self.l1_id
        account = l1.account_id.with_context(show_parent_account=True)
        return f"[{account.code}] {account.name}" if account else l1.display_name or ''

    def _get_safe_name(self):
        return self._get_record_label().replace('/', '_').replace(' ', '_')

    def _get_expected_year(self):
        fy = self.l1_id.preparation_id.fiscal_year_id
        if not fy:
            return None
        base = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)
        if base is None:
            return None
        return {'current': base, 'plus_1': base + 1, 'plus_2': base + 2}.get(self.year_type, base)

    # =========================
    # TEMPLATE VALIDATION
    # =========================
    def _find_metadata(self, ws):
        for row in ws.iter_rows(values_only=True):
            for cell in row:
                if cell and isinstance(cell, str) and 'data:' in cell.lower():
                    return cell.lower()
        return ''

    def _validate_template(self, ws):
        meta = self._find_metadata(ws)

        if not meta:
            raise ValidationError(_(
                "Invalid template: metadata line (Data: ...) not found.\n\n"
                "Please use the 'Export Template' button to get the correct file."
            ))

        year_map = {
            'current': 'current',
            'fy+1': 'plus_1',
            'plus_1': 'plus_1',
            'fy+2': 'plus_2',
            'plus_2': 'plus_2',
        }
        year_labels = {
            'current': 'Current FY',
            'plus_1': 'FY + 1',
            'plus_2': 'FY + 2',
        }

        # Extract parts: "data: l2 | current | ACCOUNT_CODE"
        parts = [p.strip() for p in meta.replace('data:', '').split('|')]
        tmpl_year_raw = parts[1] if len(parts) > 1 else ''
        tmpl_account  = parts[2] if len(parts) > 2 else ''

        mapped_year = year_map.get(tmpl_year_raw.strip().lower())
        expected_year = self._get_expected_year()
        target_year_label = year_labels.get(self.year_type, self.year_type)

        account = self.l1_id.account_id.with_context(show_parent_account=True)
        expected_account = (account.code or '').lower()

        year_ok    = mapped_year == self.year_type
        account_ok = tmpl_account.strip() == expected_account

        if not year_ok or not account_ok:
            raise ValidationError(_(
                "Wrong template uploaded.\n\n"
                "The file you uploaded is for: %s / Account: %s\n"
                "This import expects:          %s / Account: %s\n\n"
                "To fix this:\n"
                "1. Close this dialog.\n"
                "2. Click 'Export Template' from the %s view.\n"
                "3. Fill in the amounts and import that file here."
            ) % (
                year_labels.get(mapped_year, tmpl_year_raw).capitalize() if mapped_year else tmpl_year_raw.capitalize(),
                tmpl_account.upper() or '—',
                target_year_label,
                expected_account.upper() or '—',
                target_year_label,
            ))

    # =========================
    # IMPORT
    # =========================
    @staticmethod
    def _norm_code(raw):
        """Normalise a code cell to a clean string. Spreadsheets may hand us a
        long numeric code as a float (e.g. 1e+15 or 1000000090000000.0); turn
        those back into their full integer string so matching works."""
        if raw in (None, ''):
            return ''
        if isinstance(raw, float):
            # whole number -> integer string (no scientific notation, no '.0')
            if raw == int(raw):
                return str(int(raw))
            return repr(raw)
        if isinstance(raw, int):
            return str(raw)
        return str(raw).strip()

    def _is_child_account(self, acc):
        """True if acc is the L1 account itself or a descendant of it (any
        level), using the account hierarchy (same 'child_of' relation the
        rest of the module uses). If the L1 has no account set, allow all."""
        if not acc:
            return False
        parent = self.l1_id.account_id
        if not parent:
            return True
        allowed = self.env['account.account'].with_context(
            show_parent_account=True
        ).search([('id', 'child_of', parent.id)])
        return acc.id in allowed.ids

    def _account_mode_error(self, acc):
        """Return an error string if the given account is not allowed in the
        current import_mode, else False.
          - dmfas   : account's sub-group chapter_type must be debt_receipt/debt_payment
          - payroll : account's sub-group is_salary_allowance must be True
          - standard: no restriction
        Reads chapter fields defensively since they are defined in another module.
        """
        if not acc:
            return False
        chapter = acc.with_context(show_parent_account=True).account_chapter_id
        if self.import_mode == 'dmfas':
            ctype = getattr(chapter, 'chapter_type', False) if chapter else False
            if ctype not in ('debt_receipt', 'debt_payment'):
                return (_("Account is not a Debt Receipt / Debt Payment account — "
                          "not allowed in the DMFAS template."))
        elif self.import_mode == 'payroll':
            is_sal = getattr(chapter, 'is_salary_allowance', False) if chapter else False
            if not is_sal:
                return (_("Account is not a Salary & Allowances account — "
                          "not allowed in the Payroll template."))
        return False

    def action_import(self):
        self.ensure_one()

        if not self.file:
            raise UserError(_("Please upload an Excel file before importing."))

        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(base64.b64decode(self.file)), data_only=True)
        ws = wb.active

        self._validate_template(ws)

        # Header row is row 3
        header = [str(c.value).strip().lower() if c.value else '' for c in ws[3]]

        org_idx = next((i for i, h in enumerate(header) if h == 'org code'), None)
        acc_idx = next((i for i, h in enumerate(header) if h == 'account code'), None)
        name_idx = next((i for i, h in enumerate(header) if h == 'account name'), None)
        # Legacy templates may still carry a literal 'Amount' column.
        legacy_amt_idx = next((i for i, h in enumerate(header) if h == 'amount'), None)

        if org_idx is None or acc_idx is None:
            raise ValidationError(_(
                "Template structure is invalid. Expected columns: 'Org Code', 'Account Code'.\n"
                "Please use the 'Export Template' button to get the correct file."
            ))

        # The amount columns are written by the exporter in a fixed order,
        # right after the 'Account Name' column. Their header labels carry
        # dynamic years, so we map them by position to the ordered field list
        # used on export. A legacy 'Amount' column (older files) is honoured
        # too. Any missing trailing column is simply skipped.
        AMOUNT_FIELD_ORDER = [
            'y_minus_2_approved',
            'y_minus_2_actual',
            'y_minus_1_approved',
            'current_year_approved',
            'plus_1_approved',
            'plus_2_approved',
        ]
        # Determine the amount block start.
        if name_idx is not None:
            first_amt_idx = name_idx + 1
        elif legacy_amt_idx is not None:
            first_amt_idx = legacy_amt_idx
        else:
            first_amt_idx = 4  # 0-based column E

        # Count how many amount columns actually exist after that point.
        amount_col_count = len(header) - first_amt_idx

        amount_col_map = {}
        if (legacy_amt_idx is not None
                and legacy_amt_idx == first_amt_idx
                and amount_col_count <= 1):
            # Legacy layout: a single standalone 'Amount' column, no year cols.
            amount_col_map[first_amt_idx] = 'amount'
        else:
            # New layout: year-labelled columns in the fixed field order.
            for offset, fname in enumerate(AMOUNT_FIELD_ORDER):
                col_idx = first_amt_idx + offset
                if col_idx < len(header):
                    amount_col_map[col_idx] = fname

        env = self.sudo().env
        errors = []
        allowed_org_ids, allowed_acc_ids = self._allowed_domains_ids()

        # =========================
        # VALIDATION LOOP (rows start at 4)
        # =========================
        for row_idx, row in enumerate(ws.iter_rows(min_row=4, values_only=True), start=4):
            first = str(row[0] or '').strip()
            # Stop once we reach the instructions block below the data.
            if first.upper().startswith('INSTRUCTIONS') or first.startswith('•'):
                break
            if not any(v not in (None, '') for v in row):
                # blank fill-in row — skip, don't stop (gaps must not truncate)
                continue

            org_code = self._norm_code(row[org_idx])
            acc_code = self._norm_code(row[acc_idx]) if acc_idx is not None else ''
            has_amount = any(
                c < len(row) and row[c] not in (None, '') for c in amount_col_map
            )

            # Fully empty identifiers and no amounts: nothing to validate
            if not org_code and not acc_code and not has_amount:
                continue

            segment = env['account.analytic.account']
            acc = env['account.account']
            row_desc = ''

            # ---- Organization ----
            if not org_code:
                errors.append({
                    'row': row_idx, 'code': '', 'description': '',
                    'column': 'Org Code', 'value': '',
                    'error': "Org Code is required for this row.",
                })
            else:
                segment = env['account.analytic.account'].search(
                    [('code', '=', org_code)], limit=1)
                if not segment:
                    errors.append({
                        'row': row_idx, 'code': org_code, 'description': '',
                        'column': 'Org Code', 'value': org_code,
                        'error': f"Organization code '{org_code}' does not exist in the system.",
                    })
                else:
                    row_desc = segment.name
                    if segment.id not in allowed_org_ids:
                        errors.append({
                            'row': row_idx, 'code': org_code, 'description': row_desc,
                            'column': 'Org Code', 'value': org_code,
                            'error': (f"Organization '{org_code}' is not allowed here. Only the "
                                      f"organizations available in the Organization field of this "
                                      f"budget line can be imported."),
                        })

            # ---- Account ----
            if not acc_code:
                errors.append({
                    'row': row_idx, 'code': org_code, 'description': row_desc,
                    'column': 'Account Code', 'value': '',
                    'error': "Account Code is required.",
                })
            else:
                acc = env['account.account'].with_context(show_parent_account=True).search(
                    [('code', '=', acc_code)], limit=1)
                if not acc:
                    errors.append({
                        'row': row_idx, 'code': acc_code, 'description': row_desc,
                        'column': 'Account Code', 'value': acc_code,
                        'error': f"Account code '{acc_code}' does not exist in the system.",
                    })
                elif acc.id not in allowed_acc_ids:
                    errors.append({
                        'row': row_idx, 'code': acc_code, 'description': row_desc,
                        'column': 'Account Code', 'value': acc_code,
                        'error': (f"Account '{acc_code}' is not allowed here. Only the accounts "
                                  f"available in the Account field of this budget line can be imported."),
                    })
                else:
                    mode_err = self._account_mode_error(acc)
                    if mode_err:
                        errors.append({
                            'row': row_idx, 'code': acc_code, 'description': row_desc,
                            'column': 'Account Code', 'value': acc_code, 'error': mode_err,
                        })

            # ---- Amounts ----
            for col_idx, fname in amount_col_map.items():
                if col_idx >= len(row):
                    continue
                cell_val = row[col_idx]
                if cell_val in (None, ''):
                    continue
                try:
                    float(cell_val)
                except Exception:
                    errors.append({
                        'row': row_idx,
                        'code': org_code or acc_code,
                        'description': row_desc,
                        'column': str(header[col_idx]).title() if col_idx < len(header) else fname,
                        'value': cell_val,
                        'error': 'Invalid value (expected a number)',
                    })

        # =========================
        # HANDLE ERRORS
        # =========================
        if errors:
            self.write({
                'error_count': len(errors),
                'error_file': self._generate_error_report(errors),
                'error_file_name': f'L2_import_errors_{self._get_safe_name()}_{self.year_type}.xlsx',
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
        # WRITE DATA
        # =========================
        updated = 0
        created = 0

        for row in ws.iter_rows(min_row=4, values_only=True):
            first = str(row[0] or '').strip()
            if first.upper().startswith('INSTRUCTIONS') or first.startswith('•'):
                break
            if not any(v not in (None, '') for v in row):
                continue

            org_code = self._norm_code(row[org_idx])
            acc_code = self._norm_code(row[acc_idx])
            if not org_code:
                continue

            # Collect all amount fields present in this row.
            amount_vals = {}
            for col_idx, fname in amount_col_map.items():
                if col_idx >= len(row):
                    continue
                try:
                    amount_vals[fname] = float(row[col_idx] or 0)
                except Exception:
                    amount_vals[fname] = 0.0
            segment  = env['account.analytic.account'].search([('code', '=', org_code)], limit=1)
            acc_code = self._norm_code(row[acc_idx]) if acc_idx is not None else ''
            acc      = env['account.account'].with_context(show_parent_account=True).search(
                [('code', '=', acc_code)], limit=1
            ) if acc_code else env['account.account']

            if not segment:
                continue

            acc_id = acc.id if acc else False

            # Mode-specific guard: silently skip accounts not allowed in this mode
            if acc and self._account_mode_error(acc):
                continue

            # Skip accounts not under the L1 account (validation already blocks these)
            if acc and not self._is_child_account(acc):
                continue

            rec = env['budget.preparation.l2'].search([
                ('budget_preparation_l1_id', '=', self.l1_id.id),
                ('segment1', '=', segment.id),
                ('account_id', '=', acc_id),
                ('year_type', '=', self.year_type),
            ], limit=1)

            if rec:
                rec.write(amount_vals)
                updated += 1
            else:
                env['budget.preparation.l2'].create({
                    'budget_preparation_l1_id': self.l1_id.id,
                    'segment1': segment.id,
                    'account_id': acc_id,
                    'account_sub_chapter_id': acc.account_chapter_id.id if acc else False,
                    'year_type': self.year_type,
                    **amount_vals,
                })
                created += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Complete — %s') % self._get_record_label(),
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

        title_fill  = PatternFill(start_color='C00000', fill_type='solid')
        header_fill = PatternFill(start_color='4472C4', fill_type='solid')
        highlight   = PatternFill(start_color='FFF2CC', fill_type='solid')
        center      = Alignment(horizontal='center')

        ws.merge_cells('A1:G1')
        ws['A1'] = f"Import Validation Errors — {self._get_record_label()}"
        ws['A1'].fill = title_fill
        ws['A1'].font = Font(color='FFFFFF', bold=True)
        ws['A1'].alignment = center

        ws['A3'] = 'Total Errors:'
        ws['B3'] = len(errors)

        headers = ['#', 'Code', 'Description', 'Row', 'Column', 'Invalid Value', 'Error']
        for i, h in enumerate(headers, 1):
            cell = ws.cell(5, i, h)
            cell.fill = header_fill
            cell.font = Font(color='FFFFFF', bold=True)

        for i, e in enumerate(errors, 1):
            r = 5 + i
            ws.cell(r, 1, i)
            ws.cell(r, 2, e['code'])
            ws.cell(r, 3, e['description'])
            ws.cell(r, 4, e['row'])
            ws.cell(r, 5, e['column'])
            c = ws.cell(r, 6, e['value'])
            c.fill = highlight
            ws.cell(r, 7, e['error'])

        for col in ws.columns:
            max_len = max((len(str(cell.value)) for cell in col if cell.value), default=0)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 50)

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
            'file': False,
            'file_name': False,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
