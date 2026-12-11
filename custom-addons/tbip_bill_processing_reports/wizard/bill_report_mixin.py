import base64
import io
import re

from odoo.tools import file_open

from markupsafe import Markup, escape

from odoo import models, fields, _
from odoo.exceptions import UserError

# Same display formats as the budget PDF reports: values are divided by the
# selected unit with no K / M / B suffix, the unit is stated once in a note
# above each table.
MONETARY_FORMAT_DIVISORS = {
    'default': 1,
    'k': 1000,
    'm': 1000000,
    'b': 1000000000,
}
# Images in the template served from a module, e.g. /tbip_bill_processing_reports/static/img/x.png
STATIC_IMG_RE = re.compile(r'src="/(\w+)/static/([^"?#]+\.(png|jpe?g|gif|svg))"', re.I)
# Images uploaded in the template editor, e.g. /web/image/123-1a2b3c4d/logo.png
ATTACHMENT_IMG_RE = re.compile(r'src="(?:https?://[^/"]+)?/web/(?:image|content)/(\d+)[^"]*"', re.I)
IMG_MIMETYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
                 'gif': 'image/gif', 'svg': 'image/svg+xml'}

CELL = 'border: 1px solid #000; padding: 3px; vertical-align: top;'
NUM = CELL + ' text-align: right; white-space: nowrap;'
HEAD = CELL + ' background-color: #f0f0f0; font-weight: bold; text-align: center; vertical-align: middle;'

# Column kinds used by the table / xlsx builders.
NUMERIC_KINDS = ('amount', 'percent', 'int')


class BillProcessingReportMixin(models.AbstractModel):
    """Common parts of the bill processing report wizards.

    A report defines its filters, then:
      - _report_title, _report_content_field, _report_action, _report_filename
      - _get_columns(): [(title, key, kind)], kind in no / text / date /
        amount / percent / int
      - _get_sections(): [{'title': str or None, 'rows': [dict],
        'totals': dict or None, 'columns': optional own columns}]
    The mixin gives the preview, the PDF (master PDF template with the
    table in {{object.<_report_content_field>}}) and the xlsx.
    """
    _name = 'bill.processing.report.mixin'
    _inherit = ['pdf.template.mixin']
    _description = 'Bill Processing Report Wizard Mixin'

    _report_title = ''
    _report_content_field = None
    _report_action = None
    _report_filename = 'Bill_Report'

    monetary_format = fields.Selection([
        ('default', 'Default'),
        ('k', 'Thousands (K)'),
        ('m', 'Millions (M)'),
        ('b', 'Billions (B)'),
    ], string='Amount Format', default='default', required=True)
    # {{object.printed_by}} / {{object.printed_on}}
    printed_by = fields.Char(string='Printed By', compute='_compute_printed')
    printed_on = fields.Char(string='Printed On', compute='_compute_printed')

    # Preview in the wizard before printing (same pattern as the
    # Daily Collections and accounting report wizards).
    wizard_state = fields.Selection([
        ('filter', 'Filter'),
        ('preview', 'Preview'),
    ], default='filter')
    preview_html = fields.Html(sanitize=False, readonly=True)

    def _compute_printed(self):
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        for rec in self:
            rec.printed_by = self.env.user.name
            rec.printed_on = now.strftime('%d/%m/%Y %H:%M')

    def _default_pdf_template(self):
        return self.env['pdf.template'].search(
            [('model_name', '=', self._name)], order='sequence, name', limit=1)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _format_amount(self, value):
        """Divided by the selected unit, no suffix (same as the budget PDF
        reports). The unit is stated once by _get_monetary_note_html()."""
        divisor = MONETARY_FORMAT_DIVISORS.get(self.monetary_format or 'default', 1)
        return f'{(value or 0.0) / divisor:,.2f}'

    def _get_monetary_note(self):
        fmt = self.monetary_format or 'default'
        if fmt == 'k':
            return self.env._("Note: All values are in Thousands.")
        if fmt == 'm':
            return self.env._("Note: All values are in Millions.")
        if fmt == 'b':
            return self.env._("Note: All values are in Billions.")
        return ''

    def _get_monetary_note_html(self):
        note = self._get_monetary_note()
        if not note:
            return ''
        return ('<div style="text-align: right; font-size: 10px; font-style: italic; '
                'margin-bottom: 3px;">%s</div>' % escape(note))

    def _format_date(self, value):
        return value.strftime('%d/%m/%Y') if value else ''

    def _selection_label(self, record, fname):
        if not record[fname]:
            return ''
        field = record._fields[fname]
        return dict(field._description_selection(self.env)).get(record[fname], '')

    def _build_filter_label(self, fnames):
        """'Field: value; ...' for the filters that are set, for the
        template header ({{object.filter_label}}) and the xlsx."""
        parts = []
        for fname in fnames:
            value = self[fname]
            if not value:
                continue
            field = self._fields[fname]
            if field.type == 'many2one':
                text = value.display_name
            elif field.type == 'many2many':
                text = ', '.join(value.mapped('display_name'))
            elif field.type == 'selection':
                text = self._selection_label(self, fname)
            elif field.type == 'date':
                text = self._format_date(value)
            elif field.type == 'boolean':
                text = _('Yes')
            else:
                text = str(value)
            parts.append('%s: %s' % (field._description_string(self.env), text))
        return ';  '.join(parts) or _('All')

    @staticmethod
    def _percent(part, whole):
        return (part / whole * 100.0) if whole else 0.0

    def _sum_totals(self, rows, keys):
        return {k: sum(r.get(k) or 0.0 for r in rows) for k in keys}

    def _get_next_fiscal_years(self, fiscal_year, count=2):
        """The fiscal years after the given one (FY+1, FY+2)."""
        if not fiscal_year:
            return [self.env['account.fiscal.year']] * count
        years = self.env['account.fiscal.year'].search(
            [('date_from', '>', fiscal_year.date_to)], order='date_from', limit=count)
        result = list(years)
        while len(result) < count:
            result.append(self.env['account.fiscal.year'])
        return result

    # ------------------------------------------------------------------
    # Report content (defined per report)
    # ------------------------------------------------------------------
    def _get_columns(self):
        raise NotImplementedError()

    def _get_sections(self):
        raise NotImplementedError()

    def _check_data(self):
        # On the buttons, so the user gets a plain message instead of a
        # template rendering error.
        if not any(section['rows'] for section in self._get_sections()):
            raise UserError(_("No record found for the selected filters."))

    # ------------------------------------------------------------------
    # HTML table (preview and PDF)
    # ------------------------------------------------------------------
    def _td(self, kind, value):
        if kind == 'amount':
            return f'<td style="{NUM}">{self._format_amount(value)}</td>'
        if kind == 'percent':
            return f'<td style="{NUM}">{(value or 0.0):,.2f}%</td>'
        if kind == 'int':
            return f'<td style="{NUM}">{"" if value == "" else f"{int(value or 0):,}"}</td>'
        if kind == 'date':
            return f'<td style="{CELL} text-align: center; white-space: nowrap;">{self._format_date(value)}</td>'
        if kind == 'no':
            return f'<td style="{CELL} text-align: center;">{escape(value or "")}</td>'
        return f'<td style="{CELL}">{escape(value or "")}</td>'

    def _section_table_html(self, section):
        columns = section.get('columns') or self._get_columns()
        html = []
        if section.get('title'):
            html.append('<h4 style="font-weight: bold; margin: 12px 0 4px 0;">%s</h4>'
                        % escape(section['title']))
        if any(kind == 'amount' for _title, _key, kind in columns):
            html.append(self._get_monetary_note_html())
        html += ['<table style="width: 100%; border-collapse: collapse; font-size: 10px; margin-bottom: 8px;">',
                 '<thead style="display: table-header-group;"><tr>']
        html += [f'<th style="{HEAD}">{escape(title)}</th>' for title, _key, _kind in columns]
        html.append('</tr></thead><tbody>')
        for row in section['rows']:
            html.append('<tr style="page-break-inside: avoid;">')
            html += [self._td(kind, row.get(key)) for _title, key, kind in columns]
            html.append('</tr>')
        if not section['rows']:
            html.append(f'<tr><td colspan="{len(columns)}" style="{CELL} text-align: center;"><i>%s</i></td></tr>'
                        % escape(_("No record for the selected filters.")))
        totals = section.get('totals')
        if totals and section['rows']:
            first = next((i for i, c in enumerate(columns) if c[2] in NUMERIC_KINDS), len(columns))
            html.append('<tr style="font-weight: bold; background-color: #f0f0f0;">')
            if first:
                html.append(f'<td colspan="{first}" style="{CELL}">{escape(_("Total"))}</td>')
            for _title, key, kind in columns[first:]:
                html.append(self._td(kind, totals[key]) if key in totals
                            else f'<td style="{CELL}"></td>')
            html.append('</tr>')
        html.append('</tbody></table>')
        return ''.join(html)

    def _get_report_table_html(self):
        return ''.join(self._section_table_html(s) for s in self._get_sections())

    # ------------------------------------------------------------------
    # Master PDF template
    # ------------------------------------------------------------------
    def _replace_field_placeholders(self, content):
        """{{object.field}} / <t t-out="object.field"/> -> value of the wizard field."""
        def value_of(path):
            current = self
            for part in path.strip().split('.'):
                if not hasattr(current, '_fields') or part not in current._fields:
                    return ''
                current = current[part]
            if hasattr(current, '_name'):
                return current.display_name or ''
            if isinstance(current, bool):
                return ''
            return current

        def repl(match):
            return str(escape(value_of(match.group(1))))

        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', repl, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-(?:out|field)="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'\{\{\s*object\.([^}]+?)\s*\}\}', repl, content)
        return content

    def _get_print_html(self):
        """Body of the PDF and of the preview: the selected master template
        with the table in it. Without a template the table is shown alone."""
        self.ensure_one()
        placeholder = self._report_content_field
        table = self._get_report_table_html()
        body = self._get_pdf_print_body() or '{{object.%s}}' % placeholder
        for pattern in (rf'\{{\{{\s*object\.{placeholder}\s*\}}\}}',
                        rf'<t[^>]*t-out="object\.{placeholder}"[^>]*>.*?</t>',
                        rf'<t[^>]*t-out="object\.{placeholder}"[^>]*/>'):
            body = re.sub(pattern, lambda m: table, body, flags=re.DOTALL)
        body = self._replace_field_placeholders(body)
        return Markup(self._embed_static_images(body))

    def _embed_static_images(self, html):
        """Module images (logo) as data URIs. With a /module/static/... URL
        wkhtmltopdf downloads the image over HTTP from report.url; when that
        is not reachable from the server it waits, then prints a broken image
        (same fix as the budget PDF reports)."""
        def repl(match):
            module, path, ext = match.group(1), match.group(2), match.group(3).lower()
            try:
                with file_open('%s/static/%s' % (module, path), 'rb') as f:
                    data = base64.b64encode(f.read()).decode()
            except (OSError, ValueError):
                return match.group(0)
            return 'src="data:%s;base64,%s"' % (IMG_MIMETYPES[ext], data)

        def repl_attachment(match):
            # Image uploaded into the template (logo, emblem...): an
            # attachment, embedded the same way.
            attachment = self.env['ir.attachment'].sudo().browse(int(match.group(1))).exists()
            if not attachment or not (attachment.mimetype or '').startswith('image/') \
                    or not attachment.datas:
                return match.group(0)
            return 'src="data:%s;base64,%s"' % (attachment.mimetype, attachment.datas.decode())

        html = STATIC_IMG_RE.sub(repl, html)
        return ATTACHMENT_IMG_RE.sub(repl_attachment, html)

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def _reopen_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self._report_title,
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': dict(self.env.context, dialog_size='extra-large'),
        }

    def action_preview(self):
        self.ensure_one()
        self._check_data()
        self.write({
            'preview_html': self._get_print_html(),
            'wizard_state': 'preview',
        })
        return self._reopen_action()

    def action_back(self):
        self.ensure_one()
        self.wizard_state = 'filter'
        return self._reopen_action()

    def action_print_pdf(self):
        self.ensure_one()
        self._check_data()
        return self.env.ref(self._report_action).report_action(self)

    def action_print_xlsx(self):
        self.ensure_one()
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise UserError(_("openpyxl library is required."))
        self._check_data()

        wb = Workbook()
        ws = wb.active
        ws.title = (self._report_title or 'Report')[:31]
        bold = Font(bold=True)
        thin = Side(style='thin')
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        head_fill = PatternFill("solid", fgColor="D9E1F2")
        formats = {'amount': '#,##0.00', 'percent': '0.00"%"', 'int': '#,##0',
                   'date': 'DD/MM/YYYY'}

        sections = self._get_sections()
        width = max(len(s.get('columns') or self._get_columns()) for s in sections)
        last_col = get_column_letter(width)
        ws['A1'] = (self._report_title or '').upper()
        ws['A1'].font = Font(bold=True, size=14)
        ws.merge_cells('A1:%s1' % last_col)
        row = 2
        for line in self._get_xlsx_header_lines():
            ws.cell(row=row, column=1, value=line)
            ws.merge_cells('A%s:%s%s' % (row, last_col, row))
            row += 1
        ws.cell(row=row, column=1, value="Currency: %s" % self.env.company.currency_id.name)
        row += 1

        widths = {}
        for section in sections:
            columns = section.get('columns') or self._get_columns()
            row += 1
            if section.get('title'):
                ws.cell(row=row, column=1, value=section['title']).font = Font(bold=True, size=12)
                row += 1
            for col, (title, _key, _kind) in enumerate(columns, start=1):
                c = ws.cell(row=row, column=col, value=title)
                c.font = bold
                c.fill = head_fill
                c.border = border
                c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            rows = list(section['rows'])
            if section.get('totals') and rows:
                rows.append(dict(section['totals'], _total=True))
            for values in rows:
                row += 1
                for col, (_title, key, kind) in enumerate(columns, start=1):
                    value = values.get(key)
                    if values.get('_total') and col == 1:
                        value = "Total"
                    c = ws.cell(row=row, column=col, value=value if value is not False else None)
                    c.border = border
                    if values.get('_total'):
                        c.font = bold
                    if kind in formats:
                        c.number_format = formats[kind]
                    size = 6 if kind == 'no' else 14 if kind in formats else 26
                    widths[col] = max(widths.get(col, 0), size)
            row += 1
        for col, size in widths.items():
            ws.column_dimensions[get_column_letter(col)].width = size

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        attachment = self.env['ir.attachment'].create({
            'name': '%s.xlsx' % self._report_filename,
            'type': 'binary',
            'datas': base64.b64encode(output.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def _get_xlsx_header_lines(self):
        """Filter lines printed under the title in the xlsx."""
        return [self.filter_label] if 'filter_label' in self._fields else []
