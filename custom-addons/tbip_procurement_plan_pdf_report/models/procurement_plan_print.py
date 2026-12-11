import logging
import re

from lxml import html as lxml_html
from markupsafe import escape

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ProcurementPlanPrint(models.Model):
    """Master PDF Templates on the Annual Procurement Plan printout.

    - PDF Template on the General Statement tab: selecting one copies its
      body into the General Statement (general_content), which the user can
      then change for this plan. With no General Statement the selected (or
      first) template is printed.
    - Line tables built in the editor: a table row with
      {{object.<lines>.<field>}} is printed once per line, {{row_no}} numbers
      the lines, {{sum:object.<lines>.<field>}} gives the total.
    - The printout stays editable while the plan is in approval and after
      it is approved."""
    _name = 'procurement.plan'
    _inherit = ['procurement.plan', 'pdf.template.mixin']

    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_name', '=', 'procurement.plan')]",
        help="Layout used to print the plan. Selecting one copies it to the "
             "General Statement below, where it can be changed for this plan.")
    print_printed_by = fields.Char(string='Printed By', compute='_compute_print_printed')
    print_printed_on = fields.Char(string='Printed On', compute='_compute_print_printed')

    PRINT_LAYOUT_FIELDS = ['pdf_template_id', 'general_content']

    def _compute_print_printed(self):
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        for rec in self:
            rec.print_printed_by = self.env.user.name
            rec.print_printed_on = now.strftime('%d/%m/%Y %H:%M')

    # The printout is not plan data: editable in and after approval.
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
    # Template -> General Statement
    # ------------------------------------------------------------------
    def _get_plan_template(self):
        return self.pdf_template_id or self.env['pdf.template'].search(
            [('model_name', '=', 'procurement.plan')], order='sequence, name', limit=1)

    def _get_plan_template_body(self):
        return self._normalise_template_html(self._get_plan_template().body_html or '') or ''

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.general_content = self._normalise_template_html(rec.pdf_template_id.body_html)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('pdf_template_id') and not vals.get('general_content'):
                template = self.env['pdf.template'].browse(vals['pdf_template_id'])
                vals['general_content'] = self._normalise_template_html(template.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'general_content' not in vals:
            template = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['general_content'] = self._normalise_template_html(template.body_html) or ''
        return super().write(vals)

    def action_reload_print_template(self):
        """Discard the changes made on this plan and copy the template again."""
        for rec in self:
            template = rec._get_plan_template()
            rec.write({
                'pdf_template_id': template.id,
                'general_content': self._normalise_template_html(template.body_html) or '',
            })
        return True

    # ------------------------------------------------------------------
    # Line tables built in the editor
    # ------------------------------------------------------------------
    LINE_PLACEHOLDER_RE = re.compile(r'\{\{\s*object\.(\w+)\.([\w.]+)\s*\}\}')
    SUM_PLACEHOLDER_RE = re.compile(r'\{\{\s*sum:\s*object\.(\w+)\.(\w+)\s*\}\}')

    def _is_print_lines_field(self, fname):
        field = self._fields.get(fname)
        return bool(field) and field.type in ('one2many', 'many2many')

    def _print_line_value(self, record, path):
        current = record.sudo()
        parts = path.split('.')
        for i, part in enumerate(parts):
            if not current or part not in current._fields:
                return ''
            if i < len(parts) - 1:
                current = current[part][:1]
                continue
            field, value = current._fields[part], current[part]
            if field.type in ('monetary', 'float'):
                return f'{value or 0.0:,.2f}'
            if field.type == 'date':
                return value.strftime('%d/%m/%Y') if value else ''
            if field.type == 'datetime':
                return fields.Datetime.context_timestamp(self, value).strftime('%d/%m/%Y') if value else ''
            if field.type == 'selection':
                return dict(field._description_selection(self.env)).get(value, '') if value else ''
            if field.type == 'boolean':
                return self.env._('Yes') if value else self.env._('No')
            if field.type in ('many2one', 'one2many', 'many2many'):
                return ', '.join(value.mapped('display_name'))
            return '' if value is False or value is None else str(value)
        return ''

    def _expand_print_line_rows(self, content):
        if 'object.' not in content or '<tr' not in content:
            return content
        try:
            root = lxml_html.fragment_fromstring(content, create_parent='div')
        except Exception as e:
            _logger.warning("Plan print: layout could not be read for line rows: %s", e)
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
            if fname == 'line_ids':
                lines = lines.sorted(lambda l: (l.sequence, l.sno or 0))
            for no, line in enumerate(lines, start=1):
                def repl(match, line=line):
                    if match.group(1) != fname:
                        return match.group(0)
                    return str(escape(self._print_line_value(line, match.group(2))))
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
