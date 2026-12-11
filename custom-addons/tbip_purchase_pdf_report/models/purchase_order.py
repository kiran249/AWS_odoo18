import logging
import re

from lxml import html as lxml_html
from markupsafe import Markup, escape

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

CELL = 'border: 1px solid #000; padding: 3px 5px; vertical-align: top;'
NUM = CELL + ' text-align: right; white-space: nowrap;'
HEAD = CELL + ' background-color: #f0f0f0; font-weight: bold; text-align: center;'

TABLE_FIELDS = ('print_order_lines_table', 'print_milestone_table', 'print_approval_table')

# Standard template per document type.
DEFAULT_TEMPLATES = {
    'contract': 'tbip_purchase_pdf_report.pdf_template_contract',
    'po': 'tbip_purchase_pdf_report.pdf_template_purchase_order',
}


class PurchaseOrder(models.Model):
    """Printout of a purchase order / contract from its form with an
    editable PDF Template layout (Print Layout tab)."""
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'pdf.template.mixin']

    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_name', '=', 'purchase.order')]",
        help="Layout used to print this document. Selecting one copies it to "
             "the Print Layout below, where it can be changed for this document.")
    general_instructions = fields.Html(string='Print Layout')
    print_model_name = fields.Char(compute='_compute_print_helpers')
    print_order_lines_table = fields.Char(string='Order Lines Table', compute='_compute_print_helpers')
    print_milestone_table = fields.Char(string='Payment Milestones Table', compute='_compute_print_helpers')
    print_approval_table = fields.Char(string='Approval History Table', compute='_compute_print_helpers')
    print_printed_by = fields.Char(string='Printed By', compute='_compute_print_helpers')
    print_printed_on = fields.Char(string='Printed On', compute='_compute_print_helpers')

    PRINT_LAYOUT_FIELDS = ['pdf_template_id', 'general_instructions']

    def _compute_print_helpers(self):
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        for rec in self:
            rec.print_model_name = 'purchase.order'
            for fname in TABLE_FIELDS:
                rec[fname] = ''
            rec.print_printed_by = self.env.user.name
            rec.print_printed_on = now.strftime('%d/%m/%Y %H:%M')

    # The print layout stays editable in and after approval.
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
    # Template -> document layout
    # ------------------------------------------------------------------
    def _get_print_template(self):
        """Selected template, else the standard one of the document type,
        else the first template for purchase orders."""
        if self.pdf_template_id:
            return self.pdf_template_id
        xmlid = DEFAULT_TEMPLATES.get(self.document_type or 'po')
        template = self.env.ref(xmlid, raise_if_not_found=False) if xmlid else None
        if template and template.active:
            return template
        return self.env['pdf.template'].search(
            [('model_name', '=', 'purchase.order')], order='sequence, name', limit=1)

    def _get_pdf_print_body(self):
        self.ensure_one()
        return self.general_instructions or self._normalise_template_html(
            self._get_print_template().body_html or '') or ''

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
        for rec in self:
            template = rec._get_print_template()
            rec.write({
                'pdf_template_id': template.id,
                'general_instructions': self._normalise_template_html(template.body_html) or '',
            })
        return True

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------
    def _print_value(self, record, fname):
        field, value = record._fields[fname], record[fname]
        if field.type in ('monetary', 'float'):
            return f'{value or 0.0:,.2f}'
        if field.type == 'date':
            return value.strftime('%d/%m/%Y') if value else ''
        if field.type == 'datetime':
            return fields.Datetime.context_timestamp(self, value).strftime('%d/%m/%Y') if value else ''
        if field.type == 'boolean':
            return self.env._('Yes') if value else self.env._('No')
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, '') if value else ''
        if field.type in ('many2one', 'one2many', 'many2many'):
            return ', '.join(value.mapped('display_name'))
        if field.type == 'html':
            return Markup(value or '')
        return '' if value is False or value is None else str(value)

    def _print_field_path(self, path, record=None):
        current = (record if record is not None else self).sudo()
        parts = path.strip().split('.')
        for i, part in enumerate(parts):
            if not current or part not in current._fields:
                return ''
            if i == len(parts) - 1:
                return self._print_value(current[:1], part)
            current = current[part][:1]
        return ''

    # ------------------------------------------------------------------
    # Ready tables
    # ------------------------------------------------------------------
    def _print_table(self, columns, rows, totals=None):
        html = ['<table style="width: 100%; border-collapse: collapse; font-size: 11px; margin-bottom: 8px;">',
                '<thead style="display: table-header-group;"><tr>']
        html += ['<th style="%s">%s</th>' % (HEAD, escape(title)) for title, _k in columns]
        html.append('</tr></thead><tbody>')

        def cell(kind, value):
            if kind == 'amount':
                return '<td style="%s">%s</td>' % (NUM, f'{value or 0.0:,.2f}')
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
            html.append('<td colspan="%s" style="%s">%s</td>' % (first, CELL, escape(self.env._('Total'))))
            for i in range(first, len(columns)):
                html.append(cell(columns[i][1], totals[i]) if i in totals else '<td style="%s"></td>' % CELL)
            html.append('</tr>')
        html.append('</tbody></table>')
        return ''.join(html)

    def _print_order_lines_table(self):
        _ = self.env._
        lines = self.sudo().order_line.filtered(lambda l: not l.display_type)
        rows = [[str(no), l.product_id.display_name or '', l.name or '', f'{l.product_qty:,.2f}',
                 l.product_uom.name or '', l.price_unit, l.price_subtotal]
                for no, l in enumerate(lines, start=1)]
        return self._print_table(
            [(_('No'), 'text'), (_('Product'), 'text'), (_('Description'), 'text'), (_('Quantity'), 'text'),
             (_('Unit'), 'text'), (_('Unit Price'), 'amount'), (_('Amount'), 'amount')],
            rows, {6: sum(lines.mapped('price_subtotal'))})

    def _print_milestone_table(self):
        _ = self.env._
        lines = self.sudo().payment_milestone_ids if 'payment_milestone_ids' in self._fields else []
        rows = [[m.name or '', m.schedule_date, f'{m.percentage or 0.0:,.2f}%',
                 m.amount, m.retention_amount, m.payable_amount] for m in lines]
        return self._print_table(
            [(_('Milestone'), 'text'), (_('Schedule Date'), 'date'), (_('Share'), 'text'),
             (_('Amount'), 'amount'), (_('Retention'), 'amount'), (_('Payable'), 'amount')],
            rows, {3: sum(lines.mapped('amount')) if lines else 0.0,
                   4: sum(lines.mapped('retention_amount')) if lines else 0.0,
                   5: sum(lines.mapped('payable_amount')) if lines else 0.0})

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
             (_('Approved / Pending With'), 'text'), (_('Date'), 'date')], rows)

    # ------------------------------------------------------------------
    # Line tables built in the editor
    # ------------------------------------------------------------------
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
            _logger.warning("PO print: layout could not be read for line rows: %s", e)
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
            lines = self.sudo()[fname]
            if fname == 'order_line':
                lines = lines.filtered(lambda l: not l.display_type)
            for no, line in enumerate(lines, start=1):
                def repl(match, line=line):
                    if match.group(1) != fname:
                        return match.group(0)
                    return str(escape(self._print_field_path(match.group(2), record=line)))
                new_html = self.LINE_PLACEHOLDER_RE.sub(repl, row_html)
                new_html = re.sub(r'\{\{\s*row_no\s*\}\}', str(no), new_html)
                parent.insert(position, lxml_html.fragment_fromstring(new_html))
                position += 1
            parent.remove(row)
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
            return f'{sum(lines.mapped(sub) or [0.0]):,.2f}'
        return self.SUM_PLACEHOLDER_RE.sub(repl, content)

    # ------------------------------------------------------------------
    # Print
    # ------------------------------------------------------------------
    def _get_purchase_print_html(self):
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
                _logger.warning("PO print: placeholder %s failed: %s", match.group(1), e)
                return ''

        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', repl, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-(?:out|field)="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'\{\{\s*object\.([^}]+?)\s*\}\}', repl, content)
        return Markup(content)
