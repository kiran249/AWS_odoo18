from odoo import models, fields, api
import re
import logging

from odoo.tools.image import image_data_uri

_logger = logging.getLogger(__name__)


class BudgetPlan(models.Model):
    # _inherit = 'budget.plan'
    _name = 'budget.plan'
    _inherit = ['budget.plan', 'pdf.template.mixin']

    pdf_template_id = fields.Many2one('pdf.template', domain="[('model_id.model', '=', model_name)]")

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # budget_plan_report_format.js and used by the PDF report.
    monetary_format = fields.Selection(
        selection=[
            ('default', 'Default'),
            ('k', 'K'),
            ('m', 'M'),
            ('b', 'B'),
        ],
        string='Monetary Format',
        default='default',
        copy=False,
    )

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.budget_content = self._normalise_template_html(rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        if not html: return html
        for p in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>', r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(p, '', html)
        return html.strip()

    @api.model_create_multi
    def create(self, vals_list):
        for v in vals_list:
            if v.get('pdf_template_id') and not v.get('budget_content'):
                t = self.env['pdf.template'].browse(v['pdf_template_id'])
                v['budget_content'] = self._normalise_template_html(t.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'budget_content' not in vals:
            t = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['budget_content'] = self._normalise_template_html(t.body_html) or ''
        return super().write(vals)

    def _process_dynamic_placeholders(self, record_object, content=None):
        """Process dynamic placeholders in the content and replace with actual values""" 
        if not self.budget_content:
            return ''
        content = content or self.budget_content
        def get_field_value(obj, field_path):
            try:
                current = obj.sudo()
                field = None
                last_record = None 

                parts = field_path.split('.')

                for i, part in enumerate(parts):
                    if not hasattr(current, part):
                        return ''

                    if hasattr(current, '_fields') and part in current._fields:
                        field = current._fields[part]

                        if i == len(parts) - 1:
                            last_record = current
                            value = getattr(current, part)
                            break

                    current = getattr(current, part)

                    if hasattr(current, 'sudo') and hasattr(current, '_name'):
                        current = current.sudo()

                if not field:
                    return ''


                if field.type == 'binary' and last_record:
                    # Embed the image as a data URI. A /web/image/... URL makes
                    # wkhtmltopdf download it over HTTP from web.base.url /
                    # report.url; when that address isn't reachable from the
                    # server it waits ~60s, then shows a broken image.
                    if not value:
                        return ''
                    try:
                        src = image_data_uri(value)
                    except Exception:
                        return ''
                    return f'<img src="{src}" style="max-height:80px;"/>'


                if hasattr(value, 'display_name'):
                    return value.display_name or ''

                if isinstance(value, (list, tuple)):
                    return ', '.join([
                        getattr(x, 'display_name', getattr(x, 'name', ''))
                        for x in value
                    ])

                return str(value or '')

            except Exception as e:
                _logger.error(f"Error getting field value for {field_path}: {e}")
                return ''
        # Use regex substitution instead of string replacement for better accuracy
        import re
        def replace_t_out(match):
            """Replace <t t-out="object.field"></t> tags"""
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.debug(f"Replacing t-out {match.group(0)} with: {value}")
            return str(value)
        def replace_t_field(match):
            """Replace <t t-field="object.field"/> tags"""
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.debug(f"Replacing t-field {match.group(0)} with: {value}")
            return str(value)
        def replace_mustache(match):
            """Replace {{object.field}} tags"""
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.debug(f"Replacing mustache {match.group(0)} with: {value}")
            return str(value)
        # Apply replacements using regex substitution
        # Pattern 1: <t t-out="object.field_name"></t> (handles any content between tags)
        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', replace_t_out, content, flags=re.DOTALL)
        # Pattern 2: <t t-field="object.field_name"/> (self-closing)
        content = re.sub(r'<t\s+t-field="object\.([^"]+)"\s*/>', replace_t_field, content)
        # Pattern 3: {{object.field_name}}
        content = re.sub(r'\{\{\s*object\.([^}]+)\s*\}\}', replace_mustache, content)
        
        

        return content
    
    # Mirrors FORMAT_DIVISORS in budget_matrix.js (tbip_budget_plan).
    # No K/M/B suffix is rendered; the scale is stated once via
    # _get_monetary_format_note().
    MATRIX_FORMAT_DIVISORS = {
        'default': {'divisor': 1},
        'k': {'divisor': 1000},
        'm': {'divisor': 1000000},
        'b': {'divisor': 1000000000},
    }

    def action_sync_monetary_format(self, monetary_format):
        """
        Called from budget_plan_report_format.js whenever the global monetary
        format dropdown changes (and right before printing) so the hidden
        `monetary_format` field mirrors the user's selection.
        """
        if monetary_format not in self.MATRIX_FORMAT_DIVISORS:
            return False
        records = self.filtered(lambda r: r.monetary_format != monetary_format)
        if not records:
            return True
        try:
            with self.env.cr.savepoint():
                records.sudo().with_context(tracking_disable=True).write(
                    {'monetary_format': monetary_format}
                )
        except Exception as e:
            # Never block the user (e.g. locked/approved documents);
            # the report still receives the format through the context.
            _logger.warning("Could not sync monetary_format on %s: %s", records, e)
            return False
        return True

    def _get_report_monetary_format(self):
        """
        Effective format for the report: the live dropdown value passed in
        context by the JS handler, falling back to the synced field.
        """
        fmt = self.env.context.get('monetary_format')
        if fmt not in self.MATRIX_FORMAT_DIVISORS:
            fmt = self[:1].monetary_format or 'default'
        return fmt

    def _get_monetary_format_note(self):
        """
        Scale note for the report template. Empty for 'default'.
        """
        fmt = self._get_report_monetary_format()
        if fmt == 'k':
            return self.env._("Note: All values are in Thousands.")
        if fmt == 'm':
            return self.env._("Note: All values are in Millions.")
        if fmt == 'b':
            return self.env._("Note: All values are in Billions.")
        return ''

    def _format_matrix_value(self, val):
        """
        Format a matrix value according to the selected monetary format.

        Values are always divided by the selected unit (fixed scaling) and
        rendered without a K/M/B suffix — the scale is stated once via
        `_get_monetary_format_note()`. Threshold scaling is intentionally not
        applied here: mixing scaled and unscaled numbers would contradict the
        single report-level note.

        :param val: numeric value
        :return: formatted string, e.g. '11,500.00'
        """
        format_info = self.MATRIX_FORMAT_DIVISORS[self._get_report_monetary_format()]
        val = (val or 0) / format_info['divisor']
        return f"{val:,.2f}"

    def _get_translated_matrix_rows(self, rows):
        """
        Row names in matrix_data are cached at build time (usually English).
        The form shows them translated because budget.plan.read() overlays
        budget.row.item names, but the report reads matrix_data directly and
        skips that overlay. Apply the same overlay here, in the report's
        language (the printing user's language).
        """
        row_ids = [r['id'] for r in rows if isinstance(r.get('id'), int)]
        if not row_ids:
            return rows
        lang = self.env.lang or self.env.user.lang
        items = self.env['budget.row.item'].with_context(lang=lang).browse(row_ids).exists()
        name_by_id = {item.id: item.name for item in items}
        return [dict(r, name=name_by_id.get(r.get('id'), r.get('name'))) for r in rows]

    def _get_budget_matrix_html(self):
        """
        Generate an HTML table representation of the budget matrix stored in `matrix_data`.

        Respects the expand/collapse state captured from the browser via the
        `matrix_collapsed_ids` context key — a list of row IDs that were
        collapsed in the UI. Children of a collapsed row are skipped, exactly
        mirroring what the user sees on screen.

        This method transforms the JSON-based matrix structure into a fully styled HTML table
        suitable for rendering inside QWeb PDF reports. It replicates the logic used in the
        frontend (JavaScript widget), ensuring consistency between UI and report output.

        :return: HTML string containing the rendered budget matrix table.
        """
        self.ensure_one()

        matrix = self.matrix_data or {}
        rows = self._get_translated_matrix_rows(matrix.get('rows', []))
        columns = matrix.get('columns', [])
        values = matrix.get('values', {})

        def eval_formula(formula, code_map):
            """
            Evaluate a formula string (e.g., 'A-B') using a code-to-value mapping.

            Replaces all code references with their numeric values and safely evaluates
            the mathematical expression.

            :param formula: Formula string
            :param code_map: dict {code: value}
            :return: computed numeric result
            """
            if not formula or not code_pattern:
                return 0

            # Single pass with one precompiled pattern instead of one
            # re.sub per code (was the main cost on large matrices).
            expr = code_pattern.sub(
                lambda m: f"({code_map.get(m.group(1), 0)})", formula
            )

            if not re.match(r'^[\d\s+\-*/().]+$', expr):
                return 0

            try:
                return eval(expr, {"__builtins__": None}, {})
            except Exception:
                return 0


        all_codes = {r.get('code') for r in rows if r.get('code')}
        code_pattern = re.compile(
            r'\b(' + '|'.join(
                re.escape(c) for c in sorted(all_codes, key=lambda x: -len(x))
            ) + r')\b'
        ) if all_codes else None

        # Formula rows resolved deepest level first (same for every column)
        formula_rows = sorted(
            [r for r in rows if r.get('code') and r.get('formula')],
            key=lambda r: -(r.get('level', 0))
        )

        computed_values = {}

        for col in columns:
            col_id = str(col.get('id'))

            # Step 1: Seed non-formula values into code_map
            code_map = {}
            for r in rows:
                code = r.get('code')
                if not code:
                    continue
                if not r.get('formula'):
                    val = values.get(str(r.get('id')), {}).get(col_id, 0)
                    code_map[code] = val

            # Step 2: Resolve formula rows deepest level first
            for r in formula_rows:
                code_map[r['code']] = eval_formula(r['formula'], code_map)

            # Step 3: Store computed values for each row
            for row in rows:
                row_id = str(row.get('id'))

                if row.get('formula'):
                    val = code_map.get(row.get('code'), 0)

                elif row.get('is_computed') and row.get('children'):
                    val = sum(
                        computed_values.get(str(child_id), {}).get(col_id, 0)
                        or values.get(str(child_id), {}).get(col_id, 0)
                        for child_id in row.get('children')
                    )

                else:
                    val = values.get(row_id, {}).get(col_id, 0)

                if row_id not in computed_values:
                    computed_values[row_id] = {}

                computed_values[row_id][col_id] = val


        def get_text_style(row):
            """
            Convert row text_style into inline CSS styles.

            Supports bold, italic, underline, and strikethrough.

            :param row: row dict
            :return: CSS string
            """
            styles = []
            style = row.get('text_style')

            if style in ['bold', 'bold_italic']:
                styles.append("font-weight:700")
            if style in ['italic', 'bold_italic']:
                styles.append("font-style:italic")
            if style == 'underline':
                styles.append("text-decoration:underline")
            if style == 'strikethrough':
                styles.append("text-decoration:line-through")

            return "; ".join(styles)


        note = self._get_monetary_format_note()
        note_html = (
            f'<div style="text-align:right; font-size:11px; font-style:italic; '
            f'margin-bottom:4px;">{note}</div>'
        ) if note else ''

        html = f"""
		<div style="margin-top:15px; margin-bottom:15px; font-size:12px;">
		    {note_html}
		    <table class="table table-sm" style="width:100%; border-collapse:collapse;" border="1">
		        <thead style="background:#d9d9d9;">
		            <tr>
		                <th>{self.env._('Code')}</th>
		                <th>{self.env._('Description')}</th>
		"""

        for col in columns:
            html += f"<th>{col.get('display_name') or col.get('name')}</th>"

        html += f"<th>{self.env._('Total')}</th></tr></thead><tbody>"

        # matrix_collapsed_ids: list of row IDs where ui.collapsed[id]=True
        # captured from the BudgetMatrixWidget OWL component by the JS handler.
        raw_collapsed = self.env.context.get('matrix_collapsed_ids') or []
        collapsed_ids = set(
            str(int(x)) for x in raw_collapsed
            if str(x).lstrip('-').isdigit()
        )

        # Build parent → children map using the 'children' list on each row
        # (same structure as BudgetMatrixWidget.visibleRows uses).
        children_map = {}
        for row in rows:
            row_id_str = str(row.get('id'))
            for child_id in (row.get('children') or []):
                children_map.setdefault(row_id_str, []).append(str(child_id))

        # Collect all descendant IDs of collapsed rows — these are hidden.
        hidden_row_ids = set()

        def _collect_hidden(row_id_str):
            for child_id in children_map.get(row_id_str, []):
                hidden_row_ids.add(child_id)
                _collect_hidden(child_id)

        for rid in collapsed_ids:
            _collect_hidden(rid)

        for row in rows:
            row_id = str(row.get('id'))

            # Skip rows hidden because an ancestor is collapsed
            if row_id in hidden_row_ids:
                continue

            level = row.get('level', 0)

            row_color = row.get('row_color') or ""
            color_style = f"background-color:{row_color} !important;" if row_color else ""

            text_style = get_text_style(row)

            html += "<tr>"

            html += f'''
                <td style="padding:6px; padding-left:{level * 24}px; {color_style} {text_style}">
                    {row.get("code","")}
                </td>
            '''

            html += f'''
                <td style="padding:6px; padding-left:{level * 24}px; {color_style} {text_style}">
                    {row.get("name","")}
                </td>
            '''

            total = 0

            for col in columns:
                col_id = str(col.get('id'))
                val = computed_values.get(row_id, {}).get(col_id, 0)

                total += val

                cell_style = ""
                if row.get('is_computed') or row.get('formula'):
                    cell_style = "font-weight:bold; color:#5b3cc4;"

                html += f'''
                    <td style="text-align:right; padding:6px; {cell_style}">
                        {self._format_matrix_value(val)}
                    </td>
                '''

            html += f'''
                <td style="text-align:right; padding:6px; font-weight:bold;">
                    {self._format_matrix_value(total)}
                </td>
            '''

            html += "</tr>"

        html += "</tbody></table></div>"

        return html


    def _process_budget_content(self):
        self.ensure_one()

        content = self.budget_content or ""

        matrix_html = self._get_budget_matrix_html()

        content = re.sub(
            r'<t[^>]*t-out="object\.matrix_data"[^>]*>.*?</t>',
            matrix_html,
            content,
            flags=re.DOTALL
        )

        content = re.sub(
            r'<t[^>]*t-out="object\.matrix_data"[^>]*/>',
            matrix_html,
            content
        )

        
        content = self._process_dynamic_placeholders(self, content=content)

        return content