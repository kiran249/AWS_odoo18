import base64
import logging
import re

from lxml import html as lxml_html
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.tools import file_open
from odoo.tools.image import image_data_uri

_logger = logging.getLogger(__name__)

MONETARY_FORMAT_DIVISORS = {'default': 1, 'k': 1000, 'm': 1000000, 'b': 1000000000}

# Images in the layout served from a module, e.g. /tbip_project_pdf_report/static/img/x.png
STATIC_IMG_RE = re.compile(r'src="/(\w+)/static/([^"?#]+\.(png|jpe?g|gif|svg))"', re.I)
# Images uploaded in the layout editor, e.g. /web/image/123-1a2b3c4d/logo.png
ATTACHMENT_IMG_RE = re.compile(r'src="(?:https?://[^/"]+)?/web/(?:image|content)/(\d+)[^"]*"', re.I)
IMG_MIMETYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
                 'gif': 'image/gif', 'svg': 'image/svg+xml'}

CELL = 'border: 1px solid #000; padding: 3px 5px; vertical-align: top;'
NUM = CELL + ' text-align: right; white-space: nowrap;'
HEAD = CELL + ' background-color: #f0f0f0; font-weight: bold; text-align: center;'

# Table placeholders: {{object.<field>}} in the layout is replaced by the table.
TABLE_FIELDS = (
    'print_year_breakdown_table',
    'print_funding_table',
    'print_budget_code_table',
    'print_location_table',
    'print_milestone_table',
    'print_approval_table',
)


class ProjectProject(models.Model):
    """Printout of the project from its own form.

    Same pattern as the budget PDF reports: the project picks a PDF Template
    (ImpactPRO Configuration > PDF Templates), its body is copied to the
    project (Print Layout tab) where the user can change it, and the Print
    menu prints that layout with the project's values in it.

    Placeholders: {{object.<field>}} (dotted paths allowed), plus the tables
    {{object.print_year_breakdown_table}}, {{object.print_funding_table}},
    {{object.print_budget_code_table}}, {{object.print_location_table}},
    {{object.print_milestone_table}} and {{object.print_approval_table}}."""
    _name = 'project.project'
    _inherit = ['project.project', 'pdf.template.mixin']

    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_name', '=', 'project.project')]",
        help="Layout used to print the project. Selecting one copies it to "
             "the Print Layout below, where it can be changed for this project.")
    general_instructions = fields.Html(string='Print Layout')
    print_model_name = fields.Char(compute='_compute_print_helpers')
    print_monetary_format = fields.Selection([
        ('default', 'Default'),
        ('k', 'Thousands'),
        ('m', 'Millions'),
        ('b', 'Billions'),
    ], string='Amounts In', default='default', copy=False)

    # Placeholders only: listed in the placeholder picker, filled at print time.
    print_year_breakdown_table = fields.Char(
        string='Year-Wise Cost Table', compute='_compute_print_helpers')
    print_funding_table = fields.Char(
        string='Funding Sources Table', compute='_compute_print_helpers')
    print_budget_code_table = fields.Char(
        string='Budget Codes Table', compute='_compute_print_helpers')
    print_location_table = fields.Char(
        string='Beneficiary Locations Table', compute='_compute_print_helpers')
    print_milestone_table = fields.Char(
        string='Milestones Table', compute='_compute_print_helpers')
    print_approval_table = fields.Char(
        string='Approval History Table', compute='_compute_print_helpers')
    print_monetary_note = fields.Char(
        string='Amounts Note', compute='_compute_print_helpers')
    print_printed_by = fields.Char(string='Printed By', compute='_compute_print_helpers')
    print_printed_on = fields.Char(string='Printed On', compute='_compute_print_helpers')

    def _compute_print_helpers(self):
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        for rec in self:
            rec.print_model_name = 'project.project'
            for fname in TABLE_FIELDS:
                rec[fname] = ''
            rec.print_monetary_note = rec._get_print_monetary_note()
            rec.print_printed_by = self.env.user.name
            rec.print_printed_on = now.strftime('%d/%m/%Y %H:%M')

    # The print layout is not project data: it stays editable while the
    # project is in approval and after it is approved (the approval module
    # makes every other field read-only once the project has reviews).
    PRINT_LAYOUT_FIELDS = ['pdf_template_id', 'general_instructions', 'print_monetary_format']

    @api.model
    def _get_all_validation_exceptions(self):
        return list(set(super()._get_all_validation_exceptions() + self.PRINT_LAYOUT_FIELDS))

    @api.model
    def _get_under_validation_exceptions(self):
        return list(set(super()._get_under_validation_exceptions() + self.PRINT_LAYOUT_FIELDS))

    @api.model
    def _get_after_validation_exceptions(self):
        return list(set(super()._get_after_validation_exceptions() + self.PRINT_LAYOUT_FIELDS))

    # ------------------------------------------------------------------
    # Template -> project layout
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('pdf_template_id') and not vals.get('general_instructions'):
                template = self.env['pdf.template'].browse(vals['pdf_template_id'])
                vals['general_instructions'] = self._normalise_template_html(template.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'general_instructions' not in vals:
            template = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['general_instructions'] = self._normalise_template_html(template.body_html) or ''
        return super().write(vals)

    def action_reload_print_template(self):
        """Discard the changes made on this project and copy the selected
        template again (or the default one when none is selected)."""
        for rec in self:
            template = rec.pdf_template_id or self.env['pdf.template'].search(
                [('model_name', '=', 'project.project')], order='sequence, name', limit=1)
            rec.write({
                'pdf_template_id': template.id,
                'general_instructions': self._normalise_template_html(template.body_html) or '',
            })
        return True

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------
    def _get_print_monetary_note(self):
        fmt = self.print_monetary_format or 'default'
        if fmt == 'k':
            return self.env._("Note: All values are in Thousands.")
        if fmt == 'm':
            return self.env._("Note: All values are in Millions.")
        if fmt == 'b':
            return self.env._("Note: All values are in Billions.")
        return ''

    def _print_amount(self, value):
        divisor = MONETARY_FORMAT_DIVISORS.get(self.print_monetary_format or 'default', 1)
        return f'{(value or 0.0) / divisor:,.2f}'

    def _print_value(self, record, fname):
        """Printable text of record[fname]."""
        field = record._fields[fname]
        value = record[fname]
        if field.type == 'binary':
            if not value:
                return ''
            try:
                return Markup('<img src="%s" style="max-height: 80px;"/>') % image_data_uri(value)
            except Exception:
                return ''
        if field.type in ('monetary',):
            return self._print_amount(value)
        if field.type == 'float':
            return f'{value or 0.0:,.2f}'
        if field.type == 'date':
            return value.strftime('%d/%m/%Y') if value else ''
        if field.type == 'datetime':
            return fields.Datetime.context_timestamp(self, value).strftime('%d/%m/%Y %H:%M') if value else ''
        if field.type == 'boolean':
            return self.env._('Yes') if value else self.env._('No')
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, '') if value else ''
        if field.type in ('many2one',):
            return value.display_name or ''
        if field.type in ('one2many', 'many2many'):
            return ', '.join(value.mapped('display_name'))
        if field.type == 'html':
            return Markup(value or '')
        return '' if value is False or value is None else str(value)

    def _print_field_path(self, path, record=None):
        current = (record if record is not None else self).sudo()
        parts = path.strip().split('.')
        for i, part in enumerate(parts):
            if not hasattr(current, '_fields') or part not in current._fields:
                return ''
            if i == len(parts) - 1:
                return self._print_value(current[:1], part) if current else ''
            current = current[part][:1]
        return ''

    # ------------------------------------------------------------------
    # Tables
    # ------------------------------------------------------------------
    def _print_table(self, columns, rows, totals=None):
        """columns: [(title, kind)], kind text / amount / percent / date;
        rows: [[values]]; totals: {column index: value}."""
        html = []
        if any(kind == 'amount' for _t, kind in columns) and self._get_print_monetary_note():
            html.append('<div style="text-align: right; font-size: 10px; font-style: italic;">%s</div>'
                        % escape(self._get_print_monetary_note()))
        html.append('<table style="width: 100%; border-collapse: collapse; font-size: 11px; margin-bottom: 8px;">')
        html.append('<thead style="display: table-header-group;"><tr>')
        html += ['<th style="%s">%s</th>' % (HEAD, escape(title)) for title, _k in columns]
        html.append('</tr></thead><tbody>')

        def cell(kind, value):
            if kind == 'amount':
                return '<td style="%s">%s</td>' % (NUM, self._print_amount(value))
            if kind == 'percent':
                return '<td style="%s">%s%%</td>' % (NUM, f'{value or 0.0:,.2f}')
            if kind == 'date':
                return '<td style="%s text-align: center;">%s</td>' % (
                    CELL, value.strftime('%d/%m/%Y') if value else '')
            return '<td style="%s">%s</td>' % (CELL, escape(value or ''))

        for row in rows:
            html.append('<tr style="page-break-inside: avoid;">')
            html += [cell(kind, value) for (_t, kind), value in zip(columns, row)]
            html.append('</tr>')
        if not rows:
            html.append('<tr><td colspan="%s" style="%s text-align: center;"><i>%s</i></td></tr>'
                        % (len(columns), CELL, escape(self.env._('No records.'))))
        elif totals:
            first = min(totals)
            html.append('<tr style="font-weight: bold; background-color: #f0f0f0;">')
            if first:
                html.append('<td colspan="%s" style="%s">%s</td>' % (first, CELL, escape(self.env._('Total'))))
            for i in range(first, len(columns)):
                html.append(cell(columns[i][1], totals[i]) if i in totals else '<td style="%s"></td>' % CELL)
            html.append('</tr>')
        html.append('</tbody></table>')
        return ''.join(html)

    def _print_year_breakdown_table(self):
        _ = self.env._
        lines = self.sudo().year_breakdown_ids.sorted(lambda l: l.fiscal_year_id.date_from or fields.Date.today())
        rows = [[l.fiscal_year_id.display_name, l.amount, l.notes or ''] for l in lines]
        return self._print_table(
            [(_('Fiscal Year'), 'text'), (_('Amount'), 'amount'), (_('Notes'), 'text')],
            rows, {1: sum(lines.mapped('amount'))})

    def _print_funding_table(self):
        _ = self.env._
        lines = self.sudo().funding_ratio_ids
        if not lines and self.funding_agency_id:
            rows = [[self.funding_agency_id.display_name, 100.0, self.cost_estimate_total]]
            total = self.cost_estimate_total
        else:
            rows = [[l.funding_agency_id.display_name, l.percentage, l.amount] for l in lines]
            total = sum(lines.mapped('amount'))
        return self._print_table(
            [(_('Funding Source'), 'text'), (_('Share'), 'percent'), (_('Amount'), 'amount')],
            rows, {2: total})

    def _print_budget_code_table(self):
        _ = self.env._
        lines = self.sudo().budget_code_line_ids
        rows = [[l.budget_code_id.display_name, l.percentage, l.amount] for l in lines]
        return self._print_table(
            [(_('Budget Code'), 'text'), (_('Share'), 'percent'), (_('Amount'), 'amount')],
            rows, {2: sum(lines.mapped('amount'))})

    def _print_location_table(self):
        _ = self.env._
        lines = self.sudo().geo_allocation_ids
        rows = []
        for l in lines:
            place = ' / '.join(x.display_name for x in (
                l.province_id, l.district_id, l.sub_district_id, l.village_id) if x)
            rows.append([place or l.location_id.display_name or '',
                         ', '.join(l.beneficiary_ids.mapped('display_name')),
                         l.percentage, l.amount])
        return self._print_table(
            [(_('Location'), 'text'), (_('Beneficiaries'), 'text'),
             (_('Share'), 'percent'), (_('Amount'), 'amount')],
            rows, {3: sum(lines.mapped('amount'))})

    def _print_milestone_table(self):
        _ = self.env._
        lines = self.sudo().milestone_ids
        rows = [[m.name or '', m.deadline, _('Yes') if m.is_reached else _('No'),
                 m.reached_date, m.payment_amount] for m in lines]
        return self._print_table(
            [(_('Milestone'), 'text'), (_('Deadline'), 'date'), (_('Reached'), 'text'),
             (_('Reached On'), 'date'), (_('Payment Amount'), 'amount')],
            rows, {4: sum(lines.mapped('payment_amount'))})

    def _print_approval_table(self):
        _ = self.env._
        reviews = self.sudo().review_ids.sorted('sequence') if 'review_ids' in self._fields else []
        rows = []
        for r in reviews:
            status = dict(r._fields['status']._description_selection(self.env)).get(r.status, '')
            when = fields.Datetime.context_timestamp(self, r.reviewed_date).date() if r.reviewed_date else False
            rows.append([r.definition_id.name or r.name or '', status,
                         r.done_by.name or ', '.join(r.reviewer_ids.mapped('name')), when])
        return self._print_table(
            [(_('Approval Step'), 'text'), (_('Status'), 'text'),
             (_('Approved / Pending With'), 'text'), (_('Date'), 'date')],
            rows)

    # ------------------------------------------------------------------
    # Print
    # ------------------------------------------------------------------
    def _embed_print_images(self, html):
        """Logo and other images as data URIs (wkhtmltopdf may not reach the
        server over HTTP and then prints a broken image)."""
        def repl(match):
            module, path, ext = match.group(1), match.group(2), match.group(3).lower()
            try:
                with file_open('%s/static/%s' % (module, path), 'rb') as f:
                    data = base64.b64encode(f.read()).decode()
            except (OSError, ValueError):
                return match.group(0)
            return 'src="data:%s;base64,%s"' % (IMG_MIMETYPES[ext], data)

        def repl_attachment(match):
            attachment = self.env['ir.attachment'].sudo().browse(int(match.group(1))).exists()
            if not attachment or not (attachment.mimetype or '').startswith('image/') or not attachment.datas:
                return match.group(0)
            return 'src="data:%s;base64,%s"' % (attachment.mimetype, attachment.datas.decode())

        html = STATIC_IMG_RE.sub(repl, html)
        return ATTACHMENT_IMG_RE.sub(repl_attachment, html)

    # ------------------------------------------------------------------
    # Line rows built in the editor
    # ------------------------------------------------------------------
    # {{object.<lines>.<field>}} in a table row: the row is repeated for
    # each line. {{row_no}} numbers the lines. {{sum:object.<lines>.<field>}}
    # anywhere gives the total of that field over the lines.
    LINE_PLACEHOLDER_RE = re.compile(r'\{\{\s*object\.(\w+)\.([\w.]+)\s*\}\}')
    SUM_PLACEHOLDER_RE = re.compile(r'\{\{\s*sum:\s*object\.(\w+)\.(\w+)\s*\}\}')

    def _is_print_lines_field(self, fname):
        field = self._fields.get(fname)
        return bool(field) and field.type in ('one2many', 'many2many')

    def _expand_print_line_rows(self, content):
        if 'object.' not in content or '<tr' not in content:
            return content
        try:
            root = lxml_html.fragment_fromstring(content, create_parent='div')
        except Exception as e:
            _logger.warning("Project print: layout could not be read for line rows: %s", e)
            return content
        changed = False
        for row in list(root.iter('tr')):
            row_html = lxml_html.tostring(row, encoding='unicode', with_tail=False)
            names = [m.group(1) for m in self.LINE_PLACEHOLDER_RE.finditer(row_html)
                     if self._is_print_lines_field(m.group(1))]
            if not names:
                continue
            fname = names[0]
            parent = row.getparent()
            position = parent.index(row)
            tail = row.tail
            for no, line in enumerate(self.sudo()[fname], start=1):
                def repl(match, line=line):
                    if match.group(1) != fname:
                        return match.group(0)
                    return str(escape(self._print_field_path(match.group(2), record=line)))
                new_html = self.LINE_PLACEHOLDER_RE.sub(repl, row_html)
                new_html = re.sub(r'\{\{\s*row_no\s*\}\}', str(no), new_html)
                parent.insert(position, lxml_html.fragment_fromstring(new_html))
                position += 1
            parent.remove(row)
            if position and tail:
                parent[position - 1].tail = (parent[position - 1].tail or '') + tail
            changed = True
        if not changed:
            return content
        return (root.text or '') + ''.join(
            lxml_html.tostring(child, encoding='unicode') for child in root)

    def _replace_print_sums(self, content):
        def repl(match):
            fname, sub = match.group(1), match.group(2)
            if not self._is_print_lines_field(fname):
                return ''
            lines = self.sudo()[fname]
            if sub not in lines._fields:
                return ''
            total = sum(lines.mapped(sub) or [0.0])
            if lines._fields[sub].type == 'monetary':
                return self._print_amount(total)
            return f'{total:,.2f}'
        return self.SUM_PLACEHOLDER_RE.sub(repl, content)

    def _get_project_print_html(self):
        """The project's layout with its values and tables in it."""
        self.ensure_one()
        content = self._get_pdf_print_body() or ''
        for fname in TABLE_FIELDS:
            table = None
            for pattern in (r'\{\{\s*object\.%s\s*\}\}' % fname,
                            r'<t[^>]*t-(?:out|field)="object\.%s"[^>]*>.*?</t>' % fname,
                            r'<t[^>]*t-(?:out|field)="object\.%s"[^>]*/>' % fname):
                if re.search(pattern, content, flags=re.DOTALL):
                    table = table or getattr(self, '_' + fname)()
                    content = re.sub(pattern, lambda m: table, content, flags=re.DOTALL)

        content = self._expand_print_line_rows(content)
        content = self._replace_print_sums(content)

        def repl(match):
            try:
                return str(escape(self._print_field_path(match.group(1))))
            except Exception as e:
                _logger.warning("Project print: placeholder %s failed: %s", match.group(1), e)
                return ''

        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', repl, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-(?:out|field)="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'\{\{\s*object\.([^}]+?)\s*\}\}', repl, content)
        return Markup(self._embed_print_images(content))
