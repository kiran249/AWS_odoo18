from odoo import models, fields, api
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval, time as safe_time
from collections import OrderedDict
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
import re
import logging

from odoo.tools.image import image_data_uri

_logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Monetary display format (K / M / B).
# Mirrors FORMAT_DIVISORS in tbip_monetary_formatter (monetary_field_patch.js)
# and MATRIX_FORMAT_DIVISORS in tbip_budget_plan_pdf_report.
# The selected format arrives in the report context (`monetary_format`) from
# instructions_print_current_view.js, with the hidden `monetary_format` field
# on budget.instructions as fallback. No K/M/B suffix is rendered on values;
# the scale is stated once via _get_monetary_format_note().
# ---------------------------------------------------------------------------

MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1},
    'k': {'divisor': 1000},
    'm': {'divisor': 1000000},
    'b': {'divisor': 1000000000},
}


# ---------------------------------------------------------------------------
# Print? flag on instruction lines (Revenue / Expenditure share one model)
# ---------------------------------------------------------------------------

class BudgetInstructionsLine(models.Model):
    _inherit = 'budget.instructions.line'

    include_in_instructions_report = fields.Boolean(string="Print?", default=False)


class BudgetInstructionsAdvanceLine(models.Model):
    _inherit = 'budget.instructions.advance.line'

    include_in_instructions_report = fields.Boolean(string="Print?", default=False)


class BudgetInstructions(models.Model):
    _name = 'budget.instructions'
    _inherit = ['budget.instructions', 'pdf.template.mixin']


    # model_name for the dynamic placeholder picker (view references it)
    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    general_content = fields.Html(string='Content', sanitize=False, translate=True)
    advance_lines_content = fields.Char(string='Advance Budget Lines')
    pdf_template_id = fields.Many2one('pdf.template', domain="[('model_id.model', '=', model_name)]")

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # instructions_print_current_view.js and used by the PDF report.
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

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.instructions'

    # Dummy Char fields — appear in the dynamic placeholder picker
    revenue_lines_content     = fields.Char(string='Revenue Lines')
    expenditure_lines_content = fields.Char(string='Expenditure Lines')

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.general_content = self._normalise_template_html(rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        if not html: return html
        for p in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>', r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(p, '', html)
        return html.strip()

    @api.model_create_multi
    def create(self, vals_list):
        for v in vals_list:
            if v.get('pdf_template_id') and not v.get('general_content'):
                t = self.env['pdf.template'].browse(v['pdf_template_id'])
                v['general_content'] = self._normalise_template_html(t.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'general_content' not in vals:
            t = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['general_content'] = self._normalise_template_html(t.body_html) or ''
        return super().write(vals)

    # ------------------------------------------------------------------
    # Raw SQL helpers — bypass ir.rules on account.account
    # ------------------------------------------------------------------
    def _normalize_value(self, val):
        """Normalize a DB column value that may be jsonb dict, list, or scalar."""
        if val is None:
            return ''
        if isinstance(val, dict):
            return (val.get(self.env.lang or 'en_US') or
                    (list(val.values())[0] if val else '')) or ''
        if isinstance(val, (list, tuple)):
            return self._normalize_value(val[0]) if val else ''
        return str(val).strip()

    def _get_account_label(self, account_id_int):
        """Fetch account code and name via raw SQL to bypass ir.rules."""
        if not account_id_int:
            return ''
        self.env.cr.execute(
            "SELECT code_store, name FROM account_account WHERE id = %s",
            (account_id_int,)
        )
        row = self.env.cr.fetchone()
        if not row:
            return ''
        code_store = self._normalize_value(row[0])
        name = self._normalize_value(row[1])
        return f"{code_store} {name}".strip() if code_store else name

    # ------------------------------------------------------------------
    # Helper: render a segment value as "[code] name" using display_name
    # ------------------------------------------------------------------
    def _seg_label(self, segment_record):
        """
        Render an analytic account segment as it appears in the UI:
        "[1000000090000000] Ministry of Finance".
        Uses display_name from sudo() so codes/names are formatted correctly
        regardless of ACL.
        """
        if not segment_record:
            return ''
        try:
            return segment_record.sudo().display_name or segment_record.sudo().name or ''
        except Exception:
            return segment_record.name or ''

    # ------------------------------------------------------------------
    # Print? filter (grouped or not)
    #   - none / all ticked         -> print all lines
    #   - some ticked               -> print only ticked lines
    #   group subtotals / Total are computed on the printed lines only
    # ------------------------------------------------------------------
    PRINT_FLAG_FIELD = 'include_in_instructions_report'

    def _filter_print_selected(self, records, group_fields=None):
        if not records:
            return records
        if self.PRINT_FLAG_FIELD not in records._fields:
            return records
        selected = records.filtered(lambda r: r[self.PRINT_FLAG_FIELD])
        if not selected or len(selected) == len(records):
            return records
        return selected

    # ------------------------------------------------------------------
    # View-state helpers (domain / group-by / fold from the JS context)
    # ------------------------------------------------------------------
    def _filter_eval_context(self):
        return {
            'uid': self.env.uid, 'user': self.env.user,
            'time': safe_time, 'datetime': datetime, 'date': date,
            'relativedelta': relativedelta,
            'context_today': lambda: fields.Date.context_today(self),
            'current_date': fields.Date.today(),
            'today': fields.Date.today(), 'now': fields.Datetime.now(),
        }

    def _apply_domain(self, records, domain):
        try:
            if isinstance(domain, str):
                domain = safe_eval(domain or '[]', self._filter_eval_context())
            if not domain:
                return records
            full_domain = expression.AND([[('id', 'in', records.ids)], domain])
            allowed_ids = set(self.env[records._name].sudo().search(full_domain).ids)
            return records.filtered(lambda r: r.id in allowed_ids)
        except Exception as e:
            _logger.warning("Could not apply domain %r: %s", domain, e)
            return records

    def _normalise_group_fields(self, model_name, group_by):
        if not group_by:
            return []
        if isinstance(group_by, str):
            group_by = [group_by]
        try:
            line_fields = self.env[model_name].sudo()._fields
        except Exception:
            return []
        # Keep the granularity ("write_date:month") — date groups need it
        return [g for g in group_by if g.split(':')[0] in line_fields]

    # ------------------------------------------------------------------
    # Date / datetime group buckets — same labels as the list view
    #   day "14 Oct 2026" | week "W42 2026" | month "October 2026"
    #   quarter "Q4 2026" | year "2026"   (no granularity -> month)
    # ------------------------------------------------------------------
    def _date_group_key_label(self, record, field_obj, value, granularity):
        if field_obj.type == 'datetime':
            # bucket in the user's timezone, like read_group does
            value = fields.Datetime.context_timestamp(record, value).date()
        granularity = granularity or 'month'
        if granularity == 'day':
            return value, value.strftime('%d %b %Y')
        if granularity == 'week':
            iso_year, iso_week, _wd = value.isocalendar()
            return (iso_year, iso_week), f'W{iso_week:02d} {iso_year}'
        if granularity == 'quarter':
            q = (value.month - 1) // 3 + 1
            return (value.year, q), f'Q{q} {value.year}'
        if granularity == 'year':
            return value.year, str(value.year)
        return (value.year, value.month), value.strftime('%B %Y')

    def _get_view_state(self, o2m_field, records):
        """Return (records, group_fields, fold_nodes) for one notebook tab."""
        self.ensure_one()
        if not records:
            return records, [], None
        ctx = self.env.context
        raw_domain  = ctx.get('report_line_domain',  {})
        raw_groupby = ctx.get('report_line_groupby', {})
        raw_fold    = ctx.get('report_line_fold',    {})
        domain  = raw_domain.get(o2m_field)  if isinstance(raw_domain,  dict) else raw_domain
        groupby = raw_groupby.get(o2m_field) if isinstance(raw_groupby, dict) else raw_groupby
        fold    = raw_fold.get(o2m_field)    if isinstance(raw_fold,    dict) else raw_fold
        if domain:
            records = self._apply_domain(records, domain)
        group_fields = self._normalise_group_fields(records._name, groupby) if records else []
        return records, group_fields, fold

    def _prepare_lines(self, o2m_field, lines):
        """View state + Print? filter in one call."""
        group_fields, fold_nodes = [], None
        if lines:
            lines, group_fields, fold_nodes = self._get_view_state(o2m_field, lines)
        lines = self._filter_print_selected(lines, group_fields=group_fields)
        return lines, group_fields, fold_nodes

    # ------------------------------------------------------------------
    # Fold helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _labels_match(a, b):
        a, b = str(a or '').strip(), str(b or '').strip()
        return bool(a and b and (a == b or a.endswith(b) or b.endswith(a) or a in b or b in a))

    def _match_fold_node(self, sub_ids, nodes, label=None):
        if not nodes:
            return None
        best, best_overlap = None, 0
        for node in nodes:
            overlap = len(set(node.get('ids') or []) & sub_ids)
            if overlap > best_overlap:
                best_overlap, best = overlap, node
        if best_overlap:
            return best
        if label:
            for node in nodes:
                if self._labels_match(node.get('label'), label):
                    return node
        return None

    def _order_groups_by_fold_nodes(self, groups, nodes):
        if not nodes:
            return list(groups.values())
        ordered, used_keys = [], set()
        for node in nodes:
            node_ids = set(node.get('ids') or [])
            if not node_ids:
                continue
            best_key, best_overlap = None, 0
            for key, data in groups.items():
                if key in used_keys:
                    continue
                overlap = len(set(data.get('ids') or []) & node_ids)
                if overlap > best_overlap:
                    best_overlap, best_key = overlap, key
            if best_key is not None and best_overlap:
                ordered.append(groups[best_key])
                used_keys.add(best_key)
        for node in nodes:
            for key, data in groups.items():
                if key in used_keys:
                    continue
                if self._labels_match(data.get('label'), node.get('label')):
                    ordered.append(data)
                    used_keys.add(key)
                    break
        for key, data in groups.items():
            if key not in used_keys:
                ordered.append(data)
        return ordered

    def _render_group_rows(self, recs, fields_list, row_fn, col_count, td_l, depth=0, nodes=None,
                           header_fn=None):
        if not fields_list:
            return "".join(row_fn(r, depth) for r in recs)

        spec = fields_list[0]
        field, _sep, granularity = spec.partition(':')
        field_obj = recs._fields.get(field)
        field_label = field_obj._description_string(self.env) if field_obj else field
        is_date = bool(field_obj and field_obj.type in ('date', 'datetime'))

        groups = OrderedDict()
        for r in recs:
            val = r[field]
            if is_date and val:
                key, label = self._date_group_key_label(r, field_obj, val, granularity)
            elif hasattr(val, '_name'):
                key = val.id if val else False
                label = val.sudo().display_name if val else self.env._('Undefined')
            elif val in (False, None, ''):
                key, label = False, self.env._('Undefined')
            elif field_obj and field_obj.type == 'selection':
                key = val
                label = dict(field_obj._description_selection(r.env)).get(val, str(val))
            else:
                key, label = val, str(val)
            groups.setdefault(key, {'label': label, 'ids': []})['ids'].append(r.id)

        out = ""
        for data in self._order_groups_by_fold_nodes(groups, nodes):
            ids = set(data['ids'])
            sub = recs.filtered(lambda r, ids=ids: r.id in ids)
            indent = depth * 15
            label_html = f'{field_label} : {data["label"]}'
            if header_fn:
                # group header with per-group subtotals (like the UI)
                out += header_fn(label_html, sub, indent)
            else:
                out += (
                    f'<tr><td colspan="{col_count}" '
                    f'style="{td_l} padding-left:{5 + indent}px; font-weight:bold; background:#f7f7f7;">'
                    f'{label_html}</td></tr>'
                )
            if not nodes:
                expanded, child_nodes = True, None
            else:
                matched = self._match_fold_node(ids, nodes, label=data['label'])
                if matched is not None:
                    expanded = bool(matched.get('expanded'))
                    child_nodes = matched.get('children')
                else:
                    expanded = not any(n.get('expanded') for n in nodes)
                    child_nodes = None
            if expanded:
                if len(fields_list) > 1:
                    out += self._render_group_rows(sub, fields_list[1:], row_fn, col_count,
                                                   td_l, depth + 1, child_nodes, header_fn)
                else:
                    out += "".join(row_fn(r, depth + 1) for r in sub)
        return out

    # ------------------------------------------------------------------
    # Generic table builder (flat or grouped)
    #   columns: list of (label, width, td_style, value_fn, total_fn|None)
    #   Total row merges every column before the first total column.
    # ------------------------------------------------------------------
    def _build_lines_table(self, lines, columns, empty_msg, group_fields=None,
                           fold_nodes=None, page_break_after=False):
        if not lines:
            return f'<p style="color:#888; font-size:12px;">{empty_msg}</p>'

        th = ('border:1px solid #999; padding:5px 6px; background:#d9d9d9; '
              'font-weight:bold; font-size:12px; text-align:center;')
        tdl = 'border:1px solid #ccc; padding:4px 5px; font-size:12px; text-align:left;'
        td_total = ('border:1px solid #999; padding:5px 6px; background:#f0f0f0; '
                    'font-weight:bold; font-size:12px; text-align:right;')

        def row_fn(line, depth=0):
            cells = ''
            for i, (_label, _w, style, fn, _t) in enumerate(columns):
                pad = f' padding-left:{5 + depth * 15}px;' if i == 0 and depth else ''
                cells += f'<td style="{style}{pad}">{fn(line)}</td>'
            return f'<tr>{cells}</tr>'

        wrapper_style = "page-break-inside:avoid;"
        if page_break_after:
            wrapper_style += " page-break-after:always;"

        html = (
            f'<div style="{wrapper_style}">'
            f'{self._get_monetary_format_note_html()}'
            '<table style="width:100%; border-collapse:collapse; font-size:12px; '
            'table-layout:fixed; word-wrap:break-word;" border="1"><colgroup>'
        )
        html += ''.join(f'<col style="width:{c[1]};"/>' for c in columns)
        html += '</colgroup><thead><tr>'
        html += ''.join(f'<th style="{th}">{c[0]}</th>' for c in columns)
        html += '</tr></thead><tbody>'

        first_total = next((i for i, c in enumerate(columns) if c[4]), len(columns))
        td_group = ('border:1px solid #ccc; padding:4px 5px; background:#f7f7f7; '
                    'font-weight:bold; font-size:12px;')

        def header_fn(label_html, sub, indent):
            # Label spans the non-amount columns; each amount column gets the
            # group subtotal (shown even when the group is folded).
            span = first_total or 1
            row = (f'<tr><td colspan="{span}" style="{td_group} text-align:left; '
                   f'padding-left:{5 + indent}px;">{label_html}</td>')
            for c in columns[span:]:
                row += f'<td style="{td_group} text-align:right;">{c[4](sub) if c[4] else ""}</td>'
            return row + '</tr>'

        if group_fields:
            html += self._render_group_rows(lines, group_fields, row_fn, len(columns),
                                            tdl, 0, fold_nodes, header_fn)
        else:
            html += ''.join(row_fn(line) for line in lines)

        html += '<tr>'
        if first_total:
            html += f'<td colspan="{first_total}" style="{td_total}">{self.env._("Total")}</td>'
        for c in columns[first_total:]:
            html += f'<td style="{td_total}">{c[4](lines) if c[4] else ""}</td>'
        html += '</tr></tbody></table></div>'
        return html

    # ------------------------------------------------------------------
    # Shared helpers — monetary display format (K / M / B)
    # ------------------------------------------------------------------

    def action_sync_monetary_format(self, monetary_format):
        """
        Called from instructions_print_current_view.js (in the background)
        when the report is printed, so the hidden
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
        """Scale note shown above each line table. Empty for Default."""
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

    def _fmt(self, val):
        """All PDF amounts go through here (Revenue / Expenditure / Advance
        detail rows, group rows and Total rows): selected K / M / B format."""
        try:
            return self._format_monetary_value(float(val or 0))
        except Exception:
            return "0.00"

    def _fmt_amount(self, val):
        """Same as before — currency symbol + selected K / M / B format."""
        symbol = self.currency_id.symbol or ''
        return f'{symbol} {self._fmt(val)}'

    # ------------------------------------------------------------------
    # Revenue / Expenditure table
    # ------------------------------------------------------------------
    def _render_instruction_lines_table(self, lines, empty_msg, page_break_after=False,
                                        group_fields=None, fold_nodes=None):
        """
        Fixed columns:     Organization | Ceiling Type | Planned Amount | Approved Budget
        Conditional cols:  Source of Fund (segment3), Geo-Location (segment4),
                           Project (segment5), Account, Remarks
        """
        if not lines:
            return f'<p style="color:#888; font-size:12px;">{empty_msg}</p>'

        td  = 'border:1px solid #ccc; padding:4px 5px; font-size:12px; text-align:right;'
        tdl = 'border:1px solid #ccc; padding:4px 5px; font-size:12px; text-align:left;'
        fmt = self._fmt_amount

        columns = [
            (self.env._('Organization'), '20%', tdl, lambda l: self._seg_label(l.segment1), None),
            (self.env._('Ceiling Type'), '18%', tdl,
             lambda l: l.budget_ceiling_type_id.name if l.budget_ceiling_type_id else '', None),
        ]
        if any(l.segment3 for l in lines):
            columns.append((self.env._('Source of Fund'), '12%', tdl, lambda l: self._seg_label(l.segment3), None))
        if any(l.segment4 for l in lines):
            columns.append((self.env._('Geo-Location'), '12%', tdl, lambda l: self._seg_label(l.segment4), None))
        if any(l.segment5 for l in lines):
            columns.append((self.env._('Project'), '10%', tdl, lambda l: self._seg_label(l.segment5), None))
        if any(l.account_id for l in lines):
            columns.append((self.env._('Account'), '12%', tdl,
                            lambda l: self._get_account_label(l.account_id.id if l.account_id else None), None))
        columns.append((self.env._('Planned Amount'), '15%', td, lambda l: fmt(l.planned_amount),
                        lambda ls: fmt(sum(x.planned_amount or 0.0 for x in ls))))
        columns.append((self.env._('Approved Budget'), '15%', td, lambda l: fmt(l.approved_amount),
                        lambda ls: fmt(sum(x.approved_amount or 0.0 for x in ls))))
        if any(l.reason_html for l in lines):
            columns.append((self.env._('Remarks'), '18%', tdl,
                            lambda l: re.sub(r'^<p[^>]*>|</p>$', '', (l.reason_html or '').strip()),
                            None))

        return self._build_lines_table(lines, columns, empty_msg, group_fields,
                                       fold_nodes, page_break_after)

    def _get_revenue_lines_html(self):
        """Explicit search (O2m domain is UI-only), then live view state + Print?."""
        self.ensure_one()
        lines = self.env['budget.instructions.line'].search([
            ('instructions_id', '=', self.id),
            ('budget_type', '=', 'revenue'),
        ])
        lines, group_fields, fold_nodes = self._prepare_lines('instruction_revenue_line_ids', lines)
        return self._render_instruction_lines_table(
            lines, self.env._('No Revenue Lines found.'), page_break_after=True,
            group_fields=group_fields, fold_nodes=fold_nodes,
        )

    def _get_expenditure_lines_html(self):
        self.ensure_one()
        lines = self.env['budget.instructions.line'].search([
            ('instructions_id', '=', self.id),
            ('budget_type', '=', 'expenditure'),
        ])
        lines, group_fields, fold_nodes = self._prepare_lines('instruction_expenditure_line_ids', lines)
        return self._render_instruction_lines_table(
            lines, self.env._('No Expenditure Lines found.'),
            group_fields=group_fields, fold_nodes=fold_nodes,
        )

    def _get_advance_lines_html(self):
        self.ensure_one()
        lines = self.env['budget.instructions.advance.line'].search([
            ('instructions_id', '=', self.id),
        ])
        lines, group_fields, fold_nodes = self._prepare_lines('instruction_advance_line_ids', lines)

        td  = 'border:1px solid #ccc; padding:4px 5px; font-size:12px; text-align:right;'
        tdl = 'border:1px solid #ccc; padding:4px 5px; font-size:12px; text-align:left;'
        fmt = self._fmt_amount
        columns = [
            (self.env._('Advance Budget'), '20%', tdl,
             lambda l: l.advance_budget_id.name if l.advance_budget_id else '', None),
            (self.env._('Organization'), '18%', tdl, lambda l: self._seg_label(l.segment1), None),
            (self.env._('Ceiling Type'), '20%', tdl,
             lambda l: l.budget_ceiling_type_id.name if l.budget_ceiling_type_id else '', None),
            (self.env._('Account'), '14%', tdl,
             lambda l: self._get_account_label(l.account_id.id if l.account_id else None), None),
            (self.env._('Advance Amount'), '14%', td, lambda l: fmt(l.advance_amount),
             lambda ls: fmt(sum(x.advance_amount or 0.0 for x in ls))),
            (self.env._('Balance'), '14%', td, lambda l: fmt(l.advance_balance),
             lambda ls: fmt(sum(x.advance_balance or 0.0 for x in ls))),
        ]
        return self._build_lines_table(lines, columns, self.env._('No Advance Budget Lines found.'),
                                       group_fields, fold_nodes)

    # ------------------------------------------------------------------
    # Dynamic placeholder processor
    # ------------------------------------------------------------------
    def _process_dynamic_placeholders(self, record_object, content=None):
        if not content:
            return ''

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
                if field.type == 'one2many':
                    return ''
                # Monetary header fields ({{object.amount_x}}) follow the
                # same K / M / B display format as the line tables.
                if field.type == 'monetary':
                    return self._format_monetary_value(value)
                if hasattr(value, 'display_name'):
                    return value.display_name or ''
                if isinstance(value, (list, tuple)):
                    return ', '.join([getattr(x, 'display_name', getattr(x, 'name', '')) for x in value])
                return str(value or '')
            except Exception as e:
                _logger.error(f"Error getting field value for {field_path}: {e}")
                return ''

        def replace_t_out(match):
            return str(get_field_value(record_object, match.group(1).strip()))

        def replace_t_field(match):
            return str(get_field_value(record_object, match.group(1).strip()))

        def replace_mustache(match):
            return str(get_field_value(record_object, match.group(1).strip()))

        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', replace_t_out, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-field="object\.([^"]+)"\s*/>', replace_t_field, content)
        content = re.sub(r'\{\{\s*object\.([^}]+)\s*\}\}', replace_mustache, content)
        return content

    # ------------------------------------------------------------------
    # Main entry point called from QWeb template
    # ------------------------------------------------------------------
    def _process_instructions_content(self):
        self.ensure_one()
        content = self.general_content or ''

        _PLACEHOLDER_MAP = {
            'revenue_lines_content':     self._get_revenue_lines_html,
            'expenditure_lines_content': self._get_expenditure_lines_html,
            'advance_lines_content': self._get_advance_lines_html,
        }

        for field_name, renderer in _PLACEHOLDER_MAP.items():
            html = renderer()
            for pattern in [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]:
                content = re.sub(pattern, html, content, flags=re.DOTALL)

        content = self._process_dynamic_placeholders(self, content=content)
        return content