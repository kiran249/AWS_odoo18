from odoo import models, fields, api
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval, time as safe_time
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
from collections import OrderedDict
import re
import logging

from odoo.tools.image import image_data_uri

_logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Monetary display format (K / M / B).
# Mirrors FORMAT_DIVISORS in tbip_monetary_formatter (monetary_field_patch.js).
# The selected format arrives in the report context (`monetary_format`) from
# planning_print_current_view.js, with the hidden `monetary_format` field on
# budget.planning as fallback. No K/M/B suffix is rendered on values; the
# scale is stated once via _get_monetary_format_note().
# ---------------------------------------------------------------------------

MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1},
    'k': {'divisor': 1000},
    'm': {'divisor': 1000000},
    'b': {'divisor': 1000000000},
}

# "Print?" flag on the line models (planning lines + macro indicator lines).
PRINT_FLAG_FIELD = 'include_in_planning_report'


# ---------------------------------------------------------------------------
# Print? flag on the line models
# ---------------------------------------------------------------------------

class BudgetPlanningLine(models.Model):
    _inherit = 'budget.planning.line'

    include_in_planning_report = fields.Boolean(
        string='Print?',
        default=False,
        copy=False,
        help="Tick the lines to print in the Budget Planning PDF. "
             "None ticked or all ticked prints every line.",
    )


class BudgetPlanningMacroLine(models.Model):
    _inherit = 'budget.planning.macro.line'

    include_in_planning_report = fields.Boolean(
        string='Print?',
        default=False,
        copy=False,
        help="Tick the indicators to print in the Budget Planning PDF. "
             "None ticked or all ticked prints every indicator.",
    )


class BudgetPlanning(models.Model):
    _name = 'budget.planning'
    _inherit = ['budget.planning', 'pdf.template.mixin']

    pdf_template_id = fields.Many2one('pdf.template', domain="[('model_id.model', '=', model_name)]")
    macro_indicator_content = fields.Char(string='Macro Indicators Content')

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # planning_print_current_view.js and used by the PDF report.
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
        if not html:
            return html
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

    # ------------------------------------------------------------------
    # Monetary display format
    # ------------------------------------------------------------------

    def action_sync_monetary_format(self, monetary_format):
        """
        Called from planning_print_current_view.js (in the background)
        when the global monetary format dropdown changes, so the hidden
        `monetary_format` field mirrors the user's selection.
        """
        if monetary_format not in MONETARY_FORMAT_DIVISORS:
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
        """Effective format for the PDF: the live dropdown value passed in
        context by the JS, falling back to the synced hidden field."""
        fmt = str(self.env.context.get('monetary_format') or '').lower()
        if fmt not in MONETARY_FORMAT_DIVISORS:
            fmt = self[:1].monetary_format or 'default'
        return fmt

    def _get_monetary_format_note(self):
        """Scale note shown above the Resource Envelope (planning lines) table.
        Empty for Default. The Macro Indicators table holds text values
        (rates / percentages), which are not scaled, so it gets no note."""
        fmt = self._get_report_monetary_format()
        if fmt == 'k':
            return self.env._("Note: All values are in Thousands.")
        if fmt == 'm':
            return self.env._("Note: All values are in Millions.")
        if fmt == 'b':
            return self.env._("Note: All values are in Billions.")
        return ''

    def _get_monetary_format_note_html(self):
        note = self._get_monetary_format_note()
        if not note:
            return ''
        return (
            f'<div style="text-align:right; font-size:10px; font-style:italic; '
            f'margin-bottom:3px;">{note}</div>'
        )

    def _format_monetary_value(self, val):
        """Format a monetary number per the selected display format.

        Presentation only - the value itself is never changed. Always divides
        by the selected unit (fixed scaling) and adds no K/M/B suffix:
          - default : 11,500,000.00
          - K       : 11,500.00
          - M       : 11.50
        Threshold scaling is intentionally not applied: mixing scaled and
        unscaled numbers would contradict the single scale note.
        """
        fmt = self._get_report_monetary_format()
        val = val or 0.0
        return f"{val / MONETARY_FORMAT_DIVISORS[fmt]['divisor']:,.2f}"

    # ------------------------------------------------------------------
    # Dynamic placeholders
    # ------------------------------------------------------------------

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
                    # Embed as data URI. A /web/image/... URL makes wkhtmltopdf
                    # download it over HTTP from web.base.url / report.url;
                    # when that isn't reachable from the server it waits ~60s,
                    # then shows a broken image.
                    if not value:
                        return ''
                    try:
                        src = image_data_uri(value)
                    except Exception:
                        return ''
                    return f'<img src="{src}" style="max-height:80px;"/>'

                # Monetary header fields ({{object.amount_x}}) follow the
                # same K / M / B display format as the line tables.
                if field.type == 'monetary':
                    return self._format_monetary_value(value)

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

        content = re.sub(
            r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>',
            replace_t_out, content, flags=re.DOTALL,
        )
        content = re.sub(
            r'<t\s+t-field="object\.([^"]+)"\s*/>',
            replace_t_field, content,
        )
        content = re.sub(
            r'\{\{\s*object\.([^}]+)\s*\}\}',
            replace_mustache, content,
        )
        return content

    # ------------------------------------------------------------------
    # Saved default filter (ir.filters) - used only when the print did NOT
    # come from the form with the live line widget on screen.
    # ------------------------------------------------------------------

    def _get_planning_default_filter(self, line_model_name):
        """Return the current user's active default ir.filters for the given
        model, or an empty recordset if none exists."""
        try:
            return self.env['ir.filters'].sudo().search([
                ('model_id', '=', line_model_name),
                ('user_id', '=', self.env.uid),
                ('is_default', '=', True),
                ('active', '=', True),
            ], limit=1)
        except Exception as e:
            _logger.warning("Could not read default ir.filters for %s: %s", line_model_name, e)
            return self.env['ir.filters']

    def _filter_eval_context(self):
        """Eval context for dynamic tokens that may appear in a saved domain."""
        return {
            'uid': self.env.uid,
            'user': self.env.user,
            'time': safe_time,
            'datetime': datetime,
            'date': date,
            'relativedelta': relativedelta,
            'context_today': lambda: fields.Date.context_today(self),
            'current_date': fields.Date.today(),
            'today': fields.Date.today(),
            'now': fields.Datetime.now(),
        }

    def _apply_filter_domain(self, records, filter_rec):
        """Evaluate the stored domain and keep only the records that satisfy it.
        The domain is applied via the ORM (search) so we don't re-implement any
        matching logic; we simply intersect it with the current document's lines
        and preserve the original ordering. Falls back to all records on error."""
        try:
            domain = safe_eval(filter_rec.domain or '[]', self._filter_eval_context())
            if not domain:
                return records
            full_domain = expression.AND([[('id', 'in', records.ids)], domain])
            allowed_ids = set(self.env[records._name].sudo().search(full_domain).ids)
            return records.filtered(lambda r: r.id in allowed_ids)
        except Exception as e:
            _logger.warning("Could not apply default filter domain %r: %s", filter_rec.domain, e)
            return records

    def _normalise_group_fields(self, model_name, group_by):
        """Clean a raw group_by list: coerce to list, strip any ':granularity'
        suffix (date fields), and drop anything that isn't a real field on the
        line model. Shared by the saved-filter path and the wizard path."""
        if not group_by:
            return []
        if isinstance(group_by, str):
            group_by = [group_by]
        try:
            line_fields = self.env[model_name].sudo()._fields
            return [g.split(':')[0] for g in group_by if g.split(':')[0] in line_fields]
        except Exception:
            return []

    def _get_filter_group_fields(self, filter_rec):
        """Return the base field names listed in the filter's group_by context."""
        try:
            ctx = safe_eval(filter_rec.context or '{}', self._filter_eval_context())
        except Exception as e:
            _logger.warning("Could not read default filter context %r: %s", filter_rec.context, e)
            return []
        return self._normalise_group_fields(filter_rec.model_id, ctx.get('group_by'))

    def _apply_domain(self, records, domain):
        """Same intersection logic as _apply_filter_domain, but for a raw domain
        (list or string) coming from the print wizard / injected context."""
        try:
            if isinstance(domain, str):
                domain = safe_eval(domain or '[]', self._filter_eval_context())
            if not domain:
                return records
            full_domain = expression.AND([[('id', 'in', records.ids)], domain])
            allowed_ids = set(self.env[records._name].sudo().search(full_domain).ids)
            return records.filtered(lambda r: r.id in allowed_ids)
        except Exception as e:
            _logger.warning("Could not apply report_line_domain %r: %s", domain, e)
            return records

    # ------------------------------------------------------------------
    # Live view state (domain / group-by / fold) + Print?
    # ------------------------------------------------------------------

    def _resolve_lines_view_state(self, records, domain_key, groupby_key, fold_key):
        """Return (records, group_fields, fold_nodes) for one line table.

        DOMAIN FILTER FIX:
        Previously the live UI state was only used when the domain or the
        group-by was non-empty. When the user cleared the search on screen
        (empty domain, no group-by) the report fell back to the user's saved
        DEFAULT ir.filters, so the PDF printed a filtered subset although the
        screen showed every line.

        Now: if the print JS sent the state for this table at all (the keys
        are present in the context, even when empty), the screen is the single
        source of truth. The saved default filter is used only when no live
        state was sent (e.g. printing from the list view, or from a tab that
        was not open).
        """
        ctx = self.env.context
        ui_state_sent = domain_key in ctx or groupby_key in ctx

        if ui_state_sent:
            ctx_domain = ctx.get(domain_key)
            ctx_groupby = ctx.get(groupby_key)
            if ctx_domain:
                records = self._apply_domain(records, ctx_domain)
            group_fields = self._normalise_group_fields(records._name, ctx_groupby)
            return records, group_fields, ctx.get(fold_key)

        group_fields = []
        default_filter = self._get_planning_default_filter(records._name)
        if default_filter:
            records = self._apply_filter_domain(records, default_filter)
            group_fields = self._get_filter_group_fields(default_filter)
        return records, group_fields, None

    @staticmethod
    def _get_print_selected_ids(records):
        """Return the set of ticked (Print?) record IDs for a partial selection.

        Three-state logic:
            - None ticked -> None  (print everything)
            - All ticked  -> None  (print everything)
            - Some ticked -> set() of ticked IDs (print only those)

        For grouped tables the selection is applied inside the group renderer,
        so it works with Group By as well: expanded groups print only their
        ticked lines (and are skipped when nothing is ticked), collapsed groups
        print their header exactly as shown on screen.
        """
        if not records or PRINT_FLAG_FIELD not in records._fields:
            return None
        selected = records.filtered(lambda r: r[PRINT_FLAG_FIELD])
        if not selected or len(selected) == len(records):
            return None
        return set(selected.ids)

    # ------------------------------------------------------------------
    # Resource envelope (planning_line_ids)
    # ------------------------------------------------------------------

    def _get_planning_lines_html(self):
        self.ensure_one()

        records = self.planning_line_ids.sorted(key=lambda r: (r.sequence, r.id))
        if not records:
            return f'<p>{self.env._("No Planning Lines")}</p>'

        records, group_fields, ctx_fold = self._resolve_lines_view_state(
            records,
            'report_line_domain',
            'report_line_groupby',
            'report_line_fold',
        )

        if not records:
            return f'<p>{self.env._("No Planning Lines match the selected filter")}</p>'

        # Print? selection: flat table filters right away, grouped table
        # applies it per expanded group inside render_grouped().
        selected_ids = self._get_print_selected_ids(records)
        if not group_fields and selected_ids is not None:
            records = records.filtered(lambda r: r.id in selected_ids)

        def split_label(label):
            if not label:
                return ''
            parts = label.split(' ', 1)
            if len(parts) == 2:
                return f'''
                    <div style="text-align:center;">
                        <div style="font-weight:bold;">{parts[0]}</div>
                        <div style="font-size:10px;">{parts[1]}</div>
                    </div>
                '''
            return label

        first = records[0]
        label_minus_2 = split_label(first.label_minus_2 or self.env._('FY-2'))
        label_minus_1 = split_label(first.label_minus_1 or self.env._('FY-1'))
        label_current = split_label(first.label_current or self.env._('FY'))
        label_plus_1 = split_label(first.label_plus_1 or self.env._('FY+1'))
        label_plus_2 = split_label(first.label_plus_2 or self.env._('FY+2'))

        html = f'''
        <div style="margin-top:10px; margin-bottom:10px; font-size:11px;">
            {self._get_monetary_format_note_html()}
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
                
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:6px; text-align:left;width:14% !important">{self.env._("Chapter")}</th>
                        <th style="padding:6px; text-align:left;width:14% !important">{self.env._("Sub Chapter")}</th>
                        <th style="padding:6px; text-align:left;width:14% !important">{self.env._("Account")}</th>
                        <th style="padding:6px; text-align:center;width:11% !important; white-space:normal;">{label_minus_2}</th>
                        <th style="padding:6px; text-align:center;width:11% !important; white-space:normal;">{label_minus_1}</th>
                        <th style="padding:6px; text-align:center;width:12% !important; white-space:normal;">{label_current}</th>
                        <th style="padding:6px; text-align:center;width:12% !important; white-space:normal;">{label_plus_1}</th>
                        <th style="padding:6px; text-align:center;width:12% !important; white-space:normal;">{label_plus_2}</th>
                    </tr>
                </thead>

                <tbody>
        '''

        def fmt(val):
            try:
                return self._format_monetary_value(val)
            except Exception:
                return '0.00'

        def get_account_display(account):
            if not account:
                return ''
            acc = account.sudo().with_context(show_parent_account=True)
            code = acc.code or ''
            name = acc.name or ''
            return f"{code} {name}".strip() if code else name

        def render_line_row(rec):
            indent = (rec.level or 0) * 15
            is_parent = rec.accounts_control or rec.has_children
            font_weight = 'font-weight:bold;' if is_parent else ''

            row = '<tr>'
            row += f'''
                <td style="padding:5px; {font_weight}">
                    {get_account_display(rec.account_chapter_id)}
                </td>
            '''
            row += f'''
                <td style="padding:5px; {font_weight}">
                    {get_account_display(rec.account_sub_chapter_id)}
                </td>
            '''
            row += f'''
                <td style="padding:5px; padding-left:{indent}px; {font_weight}">
                    {get_account_display(rec.account_id)}
                </td>
            '''
            row += f'<td style="text-align:right; padding:5px; {font_weight}">{fmt(rec.amt_minus_2)}</td>'
            row += f'<td style="text-align:right; padding:5px; {font_weight}">{fmt(rec.amt_minus_1)}</td>'
            row += f'<td style="text-align:right; padding:5px; {font_weight}">{fmt(rec.amt_current)}</td>'
            row += f'<td style="text-align:right; padding:5px; {font_weight}">{fmt(rec.amt_plus_1)}</td>'
            row += f'<td style="text-align:right; padding:5px; {font_weight}">{fmt(rec.amt_plus_2)}</td>'
            row += '</tr>'
            return row

        def group_label_value(rec, field):
            """Return (grouping_key, human_label) for one record + field."""
            val = rec[field]
            fdef = rec._fields.get(field)
            if hasattr(val, '_name'):
                return (val.id if val else False, val.display_name if val else self.env._('Undefined'))
            if val in (False, None, ''):
                return (False, self.env._('Undefined'))
            if fdef and fdef.type == 'selection':
                sel = dict(fdef._description_selection(rec.env))
                return (val, sel.get(val, str(val)))
            return (val, str(val))

        def group_totals(recs):
            """Sum each amount column across every line shown in the group, so the
            total on the budget-type header reflects all displayed rows."""
            return (
                sum(recs.mapped('amt_minus_2')),
                sum(recs.mapped('amt_minus_1')),
                sum(recs.mapped('amt_current')),
                sum(recs.mapped('amt_plus_1')),
                sum(recs.mapped('amt_plus_2')),
            )

        def match_fold_node(sub_ids, fold_nodes):
            """Find the client group node that corresponds to this server group.

            Both sides partition the exact same records with the same group-by,
            so the node whose id set overlaps the group is unambiguous. Matching
            on ids (not labels) keeps this robust against label/format/ordering
            differences between the browser's read_group and the ORM here.
            """
            if not fold_nodes:
                return None
            best, best_overlap = None, 0
            for node in fold_nodes:
                node_ids = set(node.get('ids') or [])
                overlap = len(node_ids & sub_ids)
                if overlap > best_overlap:
                    best, best_overlap = node, overlap
            return best if best_overlap else None

        def render_grouped(recs, fields_list, depth=0, fold_nodes=None):
            """Recursively render group headers + rows for one or more group_by
            fields, honouring the captured fold/unfold state.

            fold_nodes is the list of client fold nodes for the current level
            (None => fold tracking inactive => render everything expanded, the
            original behaviour). A collapsed group renders its header only; an
            expanded group recurses, passing that node's children down.

            Print? (selected_ids not None = partial selection):
              - expanded group : only ticked lines are printed; the header
                                 totals follow what is printed beneath it;
                                 a group with nothing ticked is skipped
              - collapsed group: header only, totals of all its lines

            Returns (html, printed_records).
            """
            empty = recs[:0]

            if not fields_list:
                if selected_ids is not None:
                    recs = recs.filtered(lambda r: r.id in selected_ids)
                return ''.join(render_line_row(r) for r in recs), recs

            field = fields_list[0]
            field_label = recs._fields[field]._description_string(self.env) if recs else field

            groups = OrderedDict()
            for r in recs:
                key, label = group_label_value(r, field)
                if key not in groups:
                    groups[key] = {'label': label, 'ids': []}
                groups[key]['ids'].append(r.id)

            fold_tracking = fold_nodes is not None
            out = ''
            printed = empty

            for data in groups.values():
                ids = set(data['ids'])
                sub = recs.filtered(lambda r, ids=ids: r.id in ids)
                indent = depth * 15

                # Fold state decided BEFORE the header, so the header totals
                # can follow the Print? selection.
                if not fold_tracking:
                    expanded = True
                    child_nodes = None
                else:
                    matched = match_fold_node(ids, fold_nodes)
                    expanded = True if matched is None else bool(matched.get('expanded'))
                    child_nodes = matched.get('children') if matched else None

                if expanded:
                    child_html, child_printed = render_grouped(
                        sub, fields_list[1:], depth + 1, child_nodes)
                    if not child_printed:
                        # Nothing ticked inside this group -> skip it.
                        continue
                    total_src = child_printed
                else:
                    child_html = ''
                    total_src = sub

                t_m2, t_m1, t_cur, t_p1, t_p2 = group_totals(total_src)

                out += f'''
                    <tr style="background:#e8e8e8;">
                        <td colspan="3" style="padding:6px; padding-left:{6 + indent}px; font-weight:bold;">
                            {field_label} : {data['label']}
                        </td>
                        <td style="text-align:right; padding:6px; font-weight:bold;">{fmt(t_m2)}</td>
                        <td style="text-align:right; padding:6px; font-weight:bold;">{fmt(t_m1)}</td>
                        <td style="text-align:right; padding:6px; font-weight:bold;">{fmt(t_cur)}</td>
                        <td style="text-align:right; padding:6px; font-weight:bold;">{fmt(t_p1)}</td>
                        <td style="text-align:right; padding:6px; font-weight:bold;">{fmt(t_p2)}</td>
                    </tr>
                '''
                out += child_html
                printed |= total_src

            return out, printed

        if group_fields:
            html += render_grouped(records, group_fields, 0, ctx_fold)[0]
        else:
            for rec in records:
                html += render_line_row(rec)

        html += '''
                </tbody>
            </table>
        </div>
        '''
        return html

    # ------------------------------------------------------------------
    # Macro indicators (macro_indicator_line_ids)
    # ------------------------------------------------------------------

    def _get_macro_indicator_html(self):
        self.ensure_one()

        lines = self.sudo().macro_indicator_line_ids.sorted(
            key=lambda l: (l.indicator_id.sequence or 0, l.code or '', l.id)
        )
        if not lines:
            return f'<p>{self.env._("No Macro Indicators")}</p>'

        lines, group_fields, ctx_fold = self._resolve_lines_view_state(
            lines,
            'report_macro_domain',
            'report_macro_groupby',
            'report_macro_fold',
        )

        if not lines:
            return f'<p>{self.env._("No Macro Indicators match the selected filter")}</p>'

        # Print? selection: flat table filters right away, grouped table
        # applies it per expanded group inside _render_macro_grouped().
        selected_ids = self._get_print_selected_ids(lines)
        if not group_fields and selected_ids is not None:
            lines = lines.filtered(lambda r: r.id in selected_ids)

        fy = self.fiscal_year_id
        year = fy.date_from.year if fy and fy.date_from else None
        headers = [
            str(year + o) if year else lbl
            for o, lbl in ((-2, self.env._('FY-2')), (-1, self.env._('FY-1')), (0, self.env._('FY')),
                           (1, self.env._('FY+1')), (2, self.env._('FY+2')))
        ]

        type_labels = dict(
            self.env['budget.macro.indicator']._fields['indicator_type']._description_selection(self.env)
        )

        def esc(v):
            return str(v or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

        def cell_value(line, val):
            val = (val or '').strip()
            if val and line.type == 'percentage' and not val.endswith('%'):
                val = f'{val} %'
            return esc(val)

        th = 'padding:6px; text-align:center; white-space:normal;'

        html = f'''
        <div style="margin-top:10px; margin-bottom:10px; font-size:11px;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:6px; text-align:left; width:25%;">{self.env._("Indicator")}</th>
                        <th style="padding:6px; text-align:left; width:10%;">{self.env._("Code")}</th>
                        <th style="padding:6px; text-align:left; width:10%;">{self.env._("Type")}</th>
                        {''.join(f'<th style="{th} width:11%;">{h}</th>' for h in headers)}
                    </tr>
                </thead>
                <tbody>
        '''

        def row_html(line):
            return f'''
                    <tr>
                        <td style="padding:5px;">{esc(line.indicator_id.display_name)}</td>
                        <td style="padding:5px;">{esc(line.code)}</td>
                        <td style="padding:5px;">{esc(type_labels.get(line.type, line.type))}</td>
                        <td style="padding:5px; text-align:right;">{cell_value(line, line.fy_minus_2)}</td>
                        <td style="padding:5px; text-align:right;">{cell_value(line, line.fy_minus_1)}</td>
                        <td style="padding:5px; text-align:right;">{cell_value(line, line.fy)}</td>
                        <td style="padding:5px; text-align:right;">{cell_value(line, line.fy_plus_1)}</td>
                        <td style="padding:5px; text-align:right;">{cell_value(line, line.fy_plus_2)}</td>
                    </tr>
            '''

        if group_fields:
            html += self._render_macro_grouped(
                lines, group_fields, row_html, 0, ctx_fold,
                selected_ids=selected_ids,
            )[0]
        else:
            html += ''.join(row_html(l) for l in lines)

        html += '''
                </tbody>
            </table>
        </div>
        '''
        return html

    @staticmethod
    def _report_group_key_label(rec, field):
        """(grouping_key, human_label) of one record for one group-by field."""
        val = rec[field]
        fdef = rec._fields.get(field)
        if hasattr(val, '_name'):
            return (val.id if val else False, val.display_name if val else rec.env._('Undefined'))
        if val in (False, None, ''):
            return (False, rec.env._('Undefined'))
        if fdef and fdef.type == 'selection':
            sel = dict(fdef._description_selection(rec.env))
            return (val, sel.get(val, str(val)))
        return (val, str(val))

    @staticmethod
    def _report_match_fold_node(sub_ids, fold_nodes):
        """Client fold node whose ids overlap this server group the most."""
        best, best_overlap = None, 0
        for node in fold_nodes or []:
            overlap = len(set(node.get('ids') or []) & sub_ids)
            if overlap > best_overlap:
                best, best_overlap = node, overlap
        return best

    def _sort_groups_like_ui(self, recs, field, groups):
        """Order groups the way the list view's read_group does, so the PDF
        matches the screen (group values ASC, empty/'Undefined' group last):
          - many2one  : comodel's _order
          - selection : selection order
          - others    : value ascending (case-insensitive for text)
        """
        fdef = recs._fields[field]
        keys = list(groups)
        real = [k for k in keys if k is not False]

        if fdef.type == 'many2one':
            ordered = self.env[fdef.comodel_name].sudo().with_context(
                active_test=False
            ).search([('id', 'in', real)]).ids
            real = [k for k in ordered if k in groups]
        elif fdef.type == 'selection':
            sel = [v for v, _l in fdef._description_selection(recs.env)]
            real.sort(key=lambda k: sel.index(k) if k in sel else len(sel))
        else:
            real.sort(key=lambda k: k.lower() if isinstance(k, str) else k)

        if False in groups:
            real.append(False)

        return [groups[k] for k in real]

    def _render_macro_grouped(self, recs, fields_list, row_html, depth=0, fold_nodes=None,
                              selected_ids=None):
        """Group headers + rows for the macro table, honouring fold/unfold.
        fold_nodes None => no fold tracking => everything expanded.

        Print? (selected_ids not None = partial selection):
          - expanded group : only ticked lines; group skipped if none ticked;
                             the count in the header follows what is printed
          - collapsed group: header only, count of all its lines

        Returns (html, printed_records).
        """
        empty = recs[:0]

        if not fields_list:
            if selected_ids is not None:
                recs = recs.filtered(lambda r: r.id in selected_ids)
            return ''.join(row_html(r) for r in recs), recs

        field = fields_list[0]
        field_label = recs._fields[field]._description_string(self.env) if recs else field

        groups = OrderedDict()
        for r in recs:
            key, label = self._report_group_key_label(r, field)
            groups.setdefault(key, {'label': label, 'ids': []})['ids'].append(r.id)

        out = ''
        printed = empty

        for data in self._sort_groups_like_ui(recs, field, groups):
            ids = set(data['ids'])
            sub = recs.filtered(lambda r, ids=ids: r.id in ids)

            if fold_nodes is None:
                expanded = True
                child_nodes = None
            else:
                matched = self._report_match_fold_node(ids, fold_nodes)
                expanded = True if matched is None else bool(matched.get('expanded'))
                child_nodes = matched.get('children') if matched else None

            if expanded:
                child_html, child_printed = self._render_macro_grouped(
                    sub, fields_list[1:], row_html, depth + 1, child_nodes,
                    selected_ids=selected_ids,
                )
                if not child_printed:
                    # Nothing ticked inside this group -> skip it.
                    continue
                count_src = child_printed
            else:
                child_html = ''
                count_src = sub

            out += f'''
                <tr style="background:#e8e8e8;">
                    <td colspan="8" style="padding:6px; padding-left:{6 + depth * 15}px; font-weight:bold;">
                        {field_label} : {data['label']} ({len(count_src)})
                    </td>
                </tr>
            '''
            out += child_html
            printed |= count_src

        return out, printed

    # ------------------------------------------------------------------
    # Content assembly
    # ------------------------------------------------------------------

    @staticmethod
    def _replace_content_placeholder(content, field_name, html):
        """Replace {{object.X}} / <t t-out="object.X">..</t> / <t t-out="object.X"/>."""
        name = re.escape(field_name)
        repl = lambda m: html  # lambda: keep backslashes in the HTML literal
        content = re.sub(r'\{\{\s*object\.%s\s*\}\}' % name, repl, content)
        content = re.sub(r'<t[^>]*t-out="object\.%s"[^>]*>.*?</t>' % name, repl, content, flags=re.DOTALL)
        content = re.sub(r'<t[^>]*t-out="object\.%s"[^>]*/>' % name, repl, content)
        return content

    def _process_budget_content(self):
        self.ensure_one()
        content = self.budget_content or ''

        if 'resource_envelope_content' in content:
            content = self._replace_content_placeholder(
                content, 'resource_envelope_content', self._get_planning_lines_html()
            )

        if 'macro_indicator_content' in content:
            content = self._replace_content_placeholder(
                content, 'macro_indicator_content', self._get_macro_indicator_html()
            )

        content = self._process_dynamic_placeholders(self, content=content)
        return content