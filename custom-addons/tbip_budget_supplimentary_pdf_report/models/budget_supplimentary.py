from odoo import models, fields, api
from odoo.exceptions import AccessError
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval, time as safe_time
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
from collections import OrderedDict
from markupsafe import escape
import re
import logging

from odoo.tools.image import image_data_uri

_logger = logging.getLogger(__name__)

PRINT_FLAG_FIELD = 'include_in_supplimentary_report'

# ---------------------------------------------------------------------------
# Shared PDF table styles (same approach as the Budget Statement PDF: every
# th/td carries its own border so the grid renders correctly in wkhtmltopdf
# with border-collapse, fixed layout + explicit widths so long labels wrap
# instead of stretching the table).
# ---------------------------------------------------------------------------

TABLE_STYLE = (
    'width:100%; border-collapse:collapse; table-layout:fixed; '
    'border:1px solid #555; font-size:11px;'
)
TH_STYLE = (
    'padding:5px 6px; border:1px solid #555; background:#f0f0f0; '
    'font-weight:bold; font-size:11px; text-align:center; '
    'vertical-align:middle; word-wrap:break-word;'
)
TD_STYLE = (
    'padding:4px 5px; border:1px solid #555; font-size:11px; '
    'text-align:left; vertical-align:top; word-wrap:break-word;'
)
TD_NUM_STYLE = (
    'padding:4px 5px; border:1px solid #555; font-size:11px; '
    'text-align:right; vertical-align:top; word-wrap:break-word;'
)
GROUP_ROW_STYLE = 'font-weight:bold; background:#f5f5f5; page-break-inside:avoid;'
TOTAL_ROW_STYLE = 'font-weight:bold; background:#e8e8e8; page-break-inside:avoid;'
DATA_ROW_STYLE = 'page-break-inside:avoid;'

# ---------------------------------------------------------------------------
# Monetary display format (K / M / B).
# Mirrors FORMAT_DIVISORS in tbip_monetary_formatter (monetary_field_patch.js)
# and MATRIX_FORMAT_DIVISORS in tbip_budget_plan_pdf_report.
# The selected format arrives in the report context (`monetary_format`) from
# supplimentary_print_current_view.js, with the hidden `monetary_format` field
# on budget.supplimentary as fallback. No K/M/B suffix is rendered on values;
# the scale is stated once via _get_monetary_format_note().
# ---------------------------------------------------------------------------

MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1},
    'k': {'divisor': 1000},
    'm': {'divisor': 1000000},
    'b': {'divisor': 1000000000},
}


class BudgetSupplimentary(models.Model):
    _name = 'budget.supplimentary'
    _inherit = ['budget.supplimentary', 'pdf.template.mixin']

    # Dummy Char fields — appear in the dynamic placeholder picker
    t0t1_content    = fields.Char(string='Tier1 Lines')
    finance_content = fields.Char(string='Financing Lines')
    pdf_template_id = fields.Many2one('pdf.template', domain="[('model_id.model', '=', model_name)]")

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # supplimentary_print_current_view.js and used by the PDF report.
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

    @api.depends()
    def _compute_request_line_row_col_count(self):
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        visible_segments = 0
        for i in range(1, 11):
            plan = self.env["account.analytic.plan"].search(
                [("segments", "=", f"segment{i}")],
                limit=1,
            )
            if plan and plan in company_allowed_plans:
                visible_segments += 1

        for rec in self:
            # segment columns
            # + distributed_budget
            # + allocated_budget
            # + additional_budget_requested
            # + include_in_supplimentary report
            rec.request_line_row_col_count = 2 + visible_segments + 4
    
    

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

    def _get_chapter_label(self, chapter_id_int):
        """Fetch account.chapter code and name via raw SQL."""
        if not chapter_id_int:
            return ''
        self.env.cr.execute(
            "SELECT code, name FROM account_chapter WHERE id = %s",
            (chapter_id_int,)
        )
        row = self.env.cr.fetchone()
        if not row:
            return ''
        code = self._normalize_value(row[0])
        name = self._normalize_value(row[1])
        return f"{name} - [{code}]".strip() if code else name


    def action_sync_monetary_format(self, monetary_format):
        """
        Called from supplimentary_print_current_view.js (in the background)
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
        """Scale note shown above the T1 / Financing tables. Empty for Default."""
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

    def _fmt_money(self, currency_symbol, val):
        """Currency symbol + formatted amount (all PDF amounts go through here:
        T1 / Financing data rows, group rows and Total rows)."""
        return f'{currency_symbol} {self._format_monetary_value(val)}'

    @staticmethod
    def _fmt_pct(val):
        return f'{(val or 0.0) * 100:,.2f}%'

    # ------------------------------------------------------------------
    # Live view state helpers (search domain / group-by / fold) + Print?
    #
    # Same mechanism as the Budget Statement PDF: the print JS reads the
    # live state of every line tab and sends it in the report context,
    # keyed by one2many field name, so each tab keeps its own state:
    #
    #   report_line_domain   {o2m_field: domain}
    #   report_line_groupby  {o2m_field: [group_by, ...]}
    #   report_line_fold     {o2m_field: [fold nodes]}
    #   report_line_state_res_id   id of the record the state belongs to
    # ------------------------------------------------------------------

    def _get_print_selected_ids(self, records):
        """Return the set of ticked (Print?) record IDs for a partial selection.

        Three-state logic:
            - None ticked -> None  (print everything)
            - All ticked  -> None  (print everything)
            - Some ticked -> set() of ticked IDs (print only those)

        For grouped tables the selection is applied inside
        _render_supplimentary_groups(), so it works with Group By as well.
        """
        if not records or PRINT_FLAG_FIELD not in records._fields:
            return None

        selected = records.filtered(lambda r: r[PRINT_FLAG_FIELD])
        if not selected or len(selected) == len(records):
            return None
        return set(selected.ids)

    def _filter_eval_context(self):
        return {
            'uid': self.env.uid,
            'user': self.env.user,
            'time': safe_time,
            'datetime': datetime,
            'date': date,
            'relativedelta': relativedelta,
            'context_today': (lambda: fields.Date.context_today(self)),
            'current_date': fields.Date.today(),
            'today': fields.Date.today(),
            'now': fields.Datetime.now(),
        }

    def _apply_domain(self, records, domain):
        """Apply the current UI search domain to the records."""
        try:
            if isinstance(domain, str):
                domain = safe_eval(domain or '[]', self._filter_eval_context())
            if not domain:
                return records

            full_domain = expression.AND([
                [('id', 'in', records.ids)],
                domain,
            ])
            allowed_ids = set(
                self.env[records._name].sudo().search(full_domain).ids
            )
            return records.filtered(lambda r: r.id in allowed_ids)

        except Exception as e:
            _logger.warning(
                "Could not apply supplimentary domain %r: %s", domain, e,
            )
            return records

    def _normalise_group_fields(self, model_name, group_by):
        """Convert the UI group-by values (field, field:month, ...) into
        real fields of the line model."""
        if not group_by:
            return []
        if isinstance(group_by, str):
            group_by = [group_by]
        try:
            line_fields = self.env[model_name].sudo()._fields
        except Exception:
            return []

        result = []
        for group_field in group_by:
            base = str(group_field).split(':')[0]
            if base in line_fields and base not in result:
                result.append(base)
        return result

    def _get_view_state(self, o2m_field, records):
        """Return (records, group_fields, fold_nodes) for one line tab."""
        self.ensure_one()

        if not records:
            return records, [], None

        ctx = self.env.context

        # State captured for another record (e.g. printing several
        # records from the list view) must not be applied here.
        state_res_id = ctx.get('report_line_state_res_id')
        if state_res_id and state_res_id != self.id:
            return records, [], None

        raw_domain = ctx.get('report_line_domain', {})
        raw_groupby = ctx.get('report_line_groupby', {})
        raw_fold = ctx.get('report_line_fold', {})

        domain = raw_domain.get(o2m_field) if isinstance(raw_domain, dict) else raw_domain
        groupby = raw_groupby.get(o2m_field) if isinstance(raw_groupby, dict) else raw_groupby
        fold = raw_fold.get(o2m_field) if isinstance(raw_fold, dict) else raw_fold

        if domain:
            records = self._apply_domain(records, domain)

        group_fields = (
            self._normalise_group_fields(records._name, groupby)
            if records else []
        )
        return records, group_fields, fold

    def _prepare_report_lines(self, o2m_field):
        """Lines of one tab after domain, group-by and Print? are applied.

        Returns (all_lines, records, group_fields, fold_nodes, selected_ids):
            all_lines    : unfiltered tab lines (for the "no lines" message)
            records      : lines to print (domain applied; for a flat table
                           the Print? selection is applied too)
            selected_ids : ticked IDs for a partial selection, else None.
                           Passed to _render_supplimentary_groups() so
                           grouped tables respect the Print? ticks as well.
        """
        self.ensure_one()
        all_lines = self.sudo()[o2m_field]
        if not all_lines:
            return all_lines, all_lines, [], None, None

        records, group_fields, fold_nodes = self._get_view_state(o2m_field, all_lines)
        selected_ids = self._get_print_selected_ids(records)

        # Flat table: filter right away. Grouped table: the renderer applies
        # the selection per group (collapsed groups keep their full totals).
        if not group_fields and selected_ids is not None:
            records = records.filtered(lambda r: r.id in selected_ids)

        return all_lines, records, group_fields, fold_nodes, selected_ids

    def _match_fold_node(self, sub_ids, nodes, label=None):
        """Match a fold node by record-id overlap first, then by label."""
        if not nodes or not isinstance(nodes, list):
            return None

        best = None
        best_overlap = 0
        for node in nodes:
            overlap = len(set(node.get('ids') or []) & sub_ids)
            if overlap > best_overlap:
                best_overlap = overlap
                best = node
        if best_overlap:
            return best

        # Collapsed groups may not carry child ids: fall back to the label.
        if label:
            label_str = str(label).strip()
            for node in nodes:
                node_label = str(node.get('label') or node.get('key') or '').strip()
                if not node_label:
                    continue
                if (
                    node_label == label_str
                    or label_str.endswith(node_label)
                    or node_label.endswith(label_str)
                    or node_label in label_str
                    or label_str in node_label
                ):
                    return node
        return None

    def _order_groups_by_fold_nodes(self, groups, nodes):
        """Reorder backend groups to match the order captured from the UI
        (ids first, then label). Unmatched groups keep backend order."""
        if not nodes:
            return list(groups.values())

        ordered = []
        used_keys = set()

        for node in nodes:
            node_ids = set(node.get('ids') or [])
            if not node_ids:
                continue
            best_key = None
            best_overlap = 0
            for key, data in groups.items():
                if key in used_keys:
                    continue
                overlap = len(set(data.get('ids') or []) & node_ids)
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_key = key
            if best_key is not None and best_overlap:
                ordered.append(groups[best_key])
                used_keys.add(best_key)

        for node in nodes:
            node_label = str(node.get('label') or '').strip()
            if not node_label:
                continue
            for key, data in groups.items():
                if key in used_keys:
                    continue
                group_label = str(data.get('label') or '').strip()
                if not group_label:
                    continue
                if (
                    group_label == node_label
                    or group_label.endswith(node_label)
                    or node_label.endswith(group_label)
                    or group_label in node_label
                    or node_label in group_label
                ):
                    ordered.append(data)
                    used_keys.add(key)
                    break

        for key, data in groups.items():
            if key not in used_keys:
                ordered.append(data)
        return ordered

    def _get_relational_label(self, val):
        """Readable label of a many2one group value without tripping the
        account access rules (parent accounts are hidden by ir.rules, so
        display_name -> code -> code_store raises AccessError even in sudo).

        account.account / account.chapter use the existing raw-SQL helpers,
        which also produce the same text the UI shows for the group.
        """
        val = val[:1]
        if val._name == 'account.account':
            return self._get_account_label(val.id) or self.env._('Undefined')
        if val._name == 'account.chapter':
            return self._get_chapter_label(val.id) or self.env._('Undefined')
        try:
            return val.with_context(show_parent_account=True).display_name or self.env._('Undefined')
        except AccessError:
            return f'{val._description or val._name} #{val.id}'

    def _group_label(self, rec, field):
        """Return (grouping key, readable label)."""
        val = rec[field]

        if hasattr(val, '_name'):
            if not val:
                return (False, self.env._('Undefined'))
            return (val.id, self._get_relational_label(val))

        if val in (False, None, ''):
            return (False, self.env._('Undefined'))

        fdef = rec._fields.get(field)
        if fdef and fdef.type == 'selection':
            sel = dict(fdef._description_selection(rec.env))
            return (val, sel.get(val, str(val)))

        return (val, str(val))

    def _render_supplimentary_groups(
        self, records, group_fields, fold_nodes, row_fn, group_row_fn,
        depth=0, selected_ids=None,
    ):
        """Recursively render grouped records, respecting the UI fold state
        and the Print? selection.

        row_fn(record, depth)            -> html of one data row
        group_row_fn(label, sub, depth)  -> html of one bold group row with
                                            aggregated totals of `sub`

        Returns (html, printed_records):
            printed_records are the lines whose amounts are represented in
            the output; the caller uses them for the Total row.

        Print? behaviour (selected_ids not None = partial selection):
            - Expanded group : only ticked lines are printed, and the group
                               total follows what is printed beneath it.
                               Expanded groups with nothing ticked are skipped.
            - Collapsed group: heading row only, with the totals of all its
                               lines (same as what the user sees in the UI).
        """
        empty = records[:0]

        if not records:
            return '', empty

        # Leaf level: plain rows, filtered by the Print? selection.
        if not group_fields:
            if selected_ids is not None:
                records = records.filtered(lambda r: r.id in selected_ids)
            return ''.join(row_fn(record, depth) for record in records), records

        field = group_fields[0]

        groups = OrderedDict()
        for record in records:
            key, label = self._group_label(record, field)
            if key not in groups:
                groups[key] = {'label': label, 'ids': []}
            groups[key]['ids'].append(record.id)

        any_expanded = (
            fold_nodes is not None
            and any(
                node.get('expanded') and node.get('ids')
                for node in (fold_nodes or [])
            )
        )

        out = ''
        printed = empty

        for data in self._order_groups_by_fold_nodes(groups, fold_nodes):
            ids = set(data['ids'])
            sub = records.filtered(lambda r, ids=ids: r.id in ids)
            if not sub:
                continue

            # Fold state is decided BEFORE rendering the group row so the
            # group totals can follow the Print? selection.
            if fold_nodes is None:
                # No fold state supplied: render expanded, like a normal list.
                expanded = True
                child_nodes = None
            else:
                matched = self._match_fold_node(ids, fold_nodes, label=data['label'])
                if matched is not None:
                    expanded = bool(matched.get('expanded'))
                    child_nodes = matched.get('children')
                else:
                    expanded = not any_expanded
                    child_nodes = None

            if expanded:
                child_html, child_printed = self._render_supplimentary_groups(
                    sub, group_fields[1:], child_nodes,
                    row_fn, group_row_fn, depth + 1,
                    selected_ids=selected_ids,
                )
                if not child_printed:
                    # Nothing ticked inside this group -> skip it.
                    continue
                out += group_row_fn(data['label'], child_printed, depth)
                out += child_html
                printed |= child_printed
            else:
                # Collapsed: heading row only, full totals.
                out += group_row_fn(data['label'], sub, depth)
                printed |= sub

        return out, printed

    # ------------------------------------------------------------------
    # Table helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _esc(value):
        return str(escape(value or ''))

    @staticmethod
    def _indent_style(depth):
        return f' padding-left:{5 + depth * 16}px;'

    def _wrap_report_table(self, header_cells, body, total_row, page_break_after):
        pb = ' page-break-after:always;' if page_break_after else ''
        return f'''
        <div style="margin-top:10px; margin-bottom:10px;{pb}">
            {self._get_monetary_format_note_html()}
            <table style="{TABLE_STYLE}">
                <thead style="display:table-header-group;">
                    <tr>{header_cells}</tr>
                </thead>
                <tbody>
                    {body}
                    {total_row}
                </tbody>
            </table>
        </div>
        '''

    @staticmethod
    def _empty_message(text, page_break_after):
        pb = ' page-break-after:always;' if page_break_after else ''
        return (
            f'<div style="{pb}"><p style="color:#888; font-size:12px; '
            f'font-style:italic;">{text}</p></div>'
        )

    # ------------------------------------------------------------------
    # Tier 1 lines (supplimentary_t1_ids)
    # ------------------------------------------------------------------
    T1_AMOUNT_FIELDS = (
        'distributed_budget',
        'allocated_budget',
        'additional_budget_requested',
        'from_undistributed',
        'from_supplimentary',
        'additional_budget_granted',
    )

    @staticmethod
    def _sum_fields(recs, field_names):
        totals = {f: 0.0 for f in field_names}
        for rec in recs:
            for f in field_names:
                totals[f] += getattr(rec, f, 0.0) or 0.0
        return totals

    def _get_supplimentary_t1_html(self, page_break_after=True):
        self.ensure_one()
        all_lines, lines, group_fields, fold_nodes, selected_ids = (
            self._prepare_report_lines('supplimentary_t1_ids'))

        if not all_lines:
            return self._empty_message(self.env._('No T1 Lines found.'), page_break_after)
        if not lines:
            return self._empty_message(
                self.env._('No T1 Lines match the current filters.'), page_break_after)

        cur = self.currency_id.symbol or ''
        money = lambda v: self._fmt_money(cur, v)
        amt_fields = self.T1_AMOUNT_FIELDS

        headers = [
            (self.env._('Organization'), 9),
            (self.env._('Program'), 9),
            (self.env._('Geo-Location'), 8),
            (self.env._('Source of Fund'), 8),
            (self.env._('Project'), 8),
            (self.env._('Account'), 10),
            (self.env._('Distributed Budget'), 8),
            (self.env._('Allocated Budget'), 8),
            (self.env._('Additional Budget Requested'), 8),
            (self.env._('From Undistributed'), 8),
            (self.env._('Supplimentary Requested'), 8),
            (self.env._('Supplimentary Granted'), 8),
        ]
        header_cells = ''.join(
            f'<th style="{TH_STYLE} width:{w}%;">{h}</th>' for h, w in headers
        )

        def amount_cells(vals):
            return ''.join(
                f'<td style="{TD_NUM_STYLE}">{money(vals[f])}</td>' for f in amt_fields
            )

        def seg(line, fname):
            val = line[fname]
            return val.name if val else ''

        def row_fn(line, depth=0):
            texts = [
                seg(line, 'segment1'),
                seg(line, 'segment3'),
                seg(line, 'segment4'),
                seg(line, 'segment5'),
                seg(line, 'segment6'),
                seg(line, 'segment7'),
            ]
            cells = ''.join(
                f'<td style="{TD_STYLE}{self._indent_style(depth) if i == 0 else ""}">'
                f'{self._esc(t)}</td>'
                for i, t in enumerate(texts)
            )
            vals = {f: getattr(line, f, 0.0) for f in amt_fields}
            return f'<tr style="{DATA_ROW_STYLE}">{cells}{amount_cells(vals)}</tr>'

        def group_row_fn(label, sub, depth):
            return (
                f'<tr style="{GROUP_ROW_STYLE}">'
                f'<td style="{TD_STYLE}{self._indent_style(depth)}" colspan="6">'
                f'{self._esc(label)}</td>'
                f'{amount_cells(self._sum_fields(sub, amt_fields))}</tr>'
            )

        body, printed = self._render_supplimentary_groups(
            lines, group_fields, fold_nodes, row_fn, group_row_fn,
            selected_ids=selected_ids)
        total_row = (
            f'<tr style="{TOTAL_ROW_STYLE}">'
            f'<td style="{TD_STYLE}" colspan="6">{self.env._("Total")}</td>'
            f'{amount_cells(self._sum_fields(printed, amt_fields))}</tr>'
        )
        return self._wrap_report_table(header_cells, body, total_row, page_break_after)

    # ------------------------------------------------------------------
    # Financing lines (finance_line_ids)
    # ------------------------------------------------------------------
    def _get_finance_lines_html(self, page_break_after=False):
        self.ensure_one()
        all_lines, lines, group_fields, fold_nodes, selected_ids = (
            self._prepare_report_lines('finance_line_ids'))

        if not all_lines:
            return self._empty_message(self.env._('No Finance Lines found.'), page_break_after)
        if not lines:
            return self._empty_message(
                self.env._('No Finance Lines match the current filters.'), page_break_after)

        cur = self.currency_id.symbol or ''
        money = lambda v: self._fmt_money(cur, v)

        fy_label = getattr(all_lines[0], 'label_current', None) or self.env._('Amount (FY)')

        headers = [
            (self.env._('Budget Type'), 9),
            (self.env._('Account'), 12),
            (self.env._('Group'), 10),
            (self.env._('Sub Group'), 10),
            (self.env._('Organization'), 8),
            (self.env._('Program'), 8),
            (self.env._('Geo-Location'), 8),
            (self.env._('Source of Fund'), 8),
            (self.env._('Project'), 8),
            (self._esc(fy_label), 9),
            (self.env._('Remarks'), 10),
        ]
        header_cells = ''.join(
            f'<th style="{TH_STYLE} width:{w}%;">{h}</th>' for h, w in headers
        )

        def sum_amt(recs):
            return sum((r.amt_current or 0.0) for r in recs)

        def seg(line, fname):
            val = line[fname]
            return val.name if val else ''

        def row_fn(line, depth=0):
            texts = [
                line.budget_type_id.name if line.budget_type_id else '',
                self._get_account_label(line.account_id.id if line.account_id else None),
                self._get_chapter_label(
                    line.account_chapter_id.id if line.account_chapter_id else None),
                self._get_chapter_label(
                    line.account_sub_chapter_id.id if line.account_sub_chapter_id else None),
                seg(line, 'segment1'),
                seg(line, 'segment2'),
                seg(line, 'segment3'),
                seg(line, 'segment4'),
                seg(line, 'segment5'),
            ]
            cells = ''.join(
                f'<td style="{TD_STYLE}{self._indent_style(depth) if i == 0 else ""}">'
                f'{self._esc(t)}</td>'
                for i, t in enumerate(texts)
            )
            return (
                f'<tr style="{DATA_ROW_STYLE}">{cells}'
                f'<td style="{TD_NUM_STYLE}">{money(line.amt_current)}</td>'
                f'<td style="{TD_STYLE}">{self._esc(line.remarks)}</td>'
                f'</tr>'
            )

        def group_row_fn(label, sub, depth):
            return (
                f'<tr style="{GROUP_ROW_STYLE}">'
                f'<td style="{TD_STYLE}{self._indent_style(depth)}" colspan="9">'
                f'{self._esc(label)}</td>'
                f'<td style="{TD_NUM_STYLE}">{money(sum_amt(sub))}</td>'
                f'<td style="{TD_STYLE}"></td>'
                f'</tr>'
            )

        body, printed = self._render_supplimentary_groups(
            lines, group_fields, fold_nodes, row_fn, group_row_fn,
            selected_ids=selected_ids)
        total_row = (
            f'<tr style="{TOTAL_ROW_STYLE}">'
            f'<td style="{TD_STYLE}" colspan="9">{self.env._("Total")}</td>'
            f'<td style="{TD_NUM_STYLE}">{money(sum_amt(printed))}</td>'
            f'<td style="{TD_STYLE}"></td>'
            f'</tr>'
        )
        return self._wrap_report_table(header_cells, body, total_row, page_break_after)

    # ------------------------------------------------------------------
    # Dynamic placeholder processing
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

    def _process_budget_content(self):
        self.ensure_one()
        content = self.budget_content or ''

        _PLACEHOLDER_MAP = {
            't0t1_content':    self._get_supplimentary_t1_html,
            'finance_content': self._get_finance_lines_html,
        }

        def _patterns(field_name):
            return [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]

        # The table placed LAST in the content must not carry
        # page-break-after (it would produce a trailing blank page).
        positions = {}
        for field_name in _PLACEHOLDER_MAP:
            starts = [
                m.start() for p in _patterns(field_name)
                for m in [re.search(p, content, flags=re.DOTALL)] if m
            ]
            if starts:
                positions[field_name] = min(starts)
        last_field = max(positions, key=positions.get) if positions else None

        for field_name, renderer in _PLACEHOLDER_MAP.items():
            if field_name not in positions:
                continue
            html = renderer(page_break_after=(field_name != last_field))
            for pattern in _patterns(field_name):
                # lambda: keep backslashes in the generated HTML literal
                content = re.sub(pattern, lambda m, h=html: h, content, flags=re.DOTALL)

        content = self._process_dynamic_placeholders(self, content=content)
        return content