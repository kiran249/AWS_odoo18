import logging
import re
from datetime import date, datetime

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval, time as safe_time

_logger = logging.getLogger(__name__)

ASSET_MODEL = 'asset.asset'

# ---------------------------------------------------------------------------
# Shared PDF table styles (same as the Revenue Shortfall / Budget Statement
# PDF: every th/td carries its own border so the grid renders correctly in
# wkhtmltopdf, fixed layout + explicit widths so long labels wrap).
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
TD_CENTER_STYLE = (
    'padding:4px 5px; border:1px solid #555; font-size:11px; '
    'text-align:center; vertical-align:top; word-wrap:break-word;'
)
GROUP_ROW_STYLE = 'font-weight:bold; background:#f5f5f5; page-break-inside:avoid;'
TOTAL_ROW_STYLE = 'font-weight:bold; background:#e8e8e8; page-break-inside:avoid;'
DATA_ROW_STYLE = 'page-break-inside:avoid;'

# Columns of the asset table: (label, width %)
COLUMNS = [
    ('Asset Code', 9),
    ('Asset Name', 19),
    ('Category', 13),
    ('Classification', 12),
    ('In Service Date', 9),
    ('Acquisition Cost', 10),
    ('Accum. Depreciation', 10),
    ('Net Book Value', 10),
    ('Status', 8),
]
LABEL_COLSPAN = 5  # group / total label spans the non-amount columns

# ---------------------------------------------------------------------------
# Monetary display format (K / M / B) - same as the Revenue Shortfall PDF.
# ---------------------------------------------------------------------------
MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1, 'suffix': ''},
    'k': {'divisor': 1000, 'suffix': 'K'},
    'm': {'divisor': 1000000, 'suffix': 'M'},
    'b': {'divisor': 1000000000, 'suffix': 'B'},
}
MONETARY_SCALINGS = ('fixed', 'threshold')
MONETARY_SCALING_PARAM = 'tbip_monetary_formatter.monetary_scaling'

GRANULARITY_LABELS = {
    'day': 'Day', 'week': 'Week', 'month': 'Month',
    'quarter': 'Quarter', 'year': 'Year',
}

# Placeholders computed at print time (field name on asset.registry.report)
DYNAMIC_PLACEHOLDERS = (
    'asset_registry_content',
    'asset_count_content',
    'total_cost_content',
    'total_depreciated_content',
    'total_nbv_content',
    'group_by_content',
    'print_date_content',
    'printed_by_content',
)


class ReportAssetRegistry(models.AbstractModel):
    """Asset Registry PDF.

    The JS (asset_registry_print_current_view.js) sends the live state of
    the Asset Registry list in the context key `asset_registry_state`:

        domain          current search domain
        group_by        ['category_id', 'in_service_date:month', ...]
        fold            fold tree [{label, expanded, ids, children}, ...]
        selected_ids    ticked rows
        domain_selected True when "Select all" (whole domain) is used

    Ticked rows behave like the Print? flag of the Revenue Shortfall PDF:
        none ticked / all ticked -> print every asset
        some ticked              -> print only the ticked assets
    """

    _name = 'report.tbip_asset_registry_pdf_report.asset_registry_pdf_report'
    _description = 'Asset Registry PDF Report'

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------
    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        template = self.env['asset.registry.report']._get_print_template()
        company = self.env.company

        state = self._get_list_state(docids, data)
        html = self._build_content(template, state)

        return {
            'doc_ids': docids,
            'doc_model': ASSET_MODEL,
            'docs': template,
            'company': company,
            'report_title': (template.report_title if template else '') or 'Asset Registry Report',
            'report_html': Markup(html),
        }

    # ------------------------------------------------------------------
    # List state
    # ------------------------------------------------------------------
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

    def _safe_domain(self, domain):
        """Evaluate / validate the UI domain. Invalid domain -> []."""
        if not domain:
            return []
        try:
            if isinstance(domain, str):
                domain = safe_eval(domain, self._filter_eval_context())
            domain = expression.normalize_domain(list(domain))
            self.env[ASSET_MODEL].search_count(domain)  # validation
            return domain
        except Exception as e:
            _logger.warning("Asset Registry PDF: ignoring invalid domain %r: %s", domain, e)
            return []

    def _normalise_group_by(self, group_by):
        """Keep only group-bys on real, groupable fields of asset.asset.
        The granularity (field:month) is kept for read_group."""
        if not group_by:
            return []
        if isinstance(group_by, str):
            group_by = [group_by]
        model_fields = self.env[ASSET_MODEL]._fields
        result = []
        for spec in group_by:
            spec = str(spec)
            base, _sep, gran = spec.partition(':')
            field = model_fields.get(base)
            if not field or not (field.store or field.group_expand):
                continue
            if field.type in ('date', 'datetime'):
                spec = f'{base}:{gran or "month"}'
            else:
                spec = base
            if spec not in result:
                result.append(spec)
        return result

    def _get_list_state(self, docids, data):
        """Return dict(domain, group_by, fold, selected_ids)."""
        ctx_state = self.env.context.get('asset_registry_state')
        if isinstance(ctx_state, dict) and ctx_state:
            domain = self._safe_domain(ctx_state.get('domain'))
            group_by = self._normalise_group_by(ctx_state.get('group_by'))
            fold = ctx_state.get('fold')
            if not group_by or not isinstance(fold, list):
                fold = None
            selected = [] if ctx_state.get('domain_selected') else (ctx_state.get('selected_ids') or [])
        else:
            # No list state (form view print, preview from the template, ...)
            ids = list(docids or []) or list(data.get('asset_ids') or [])
            domain = [('id', 'in', ids)] if ids else []
            group_by, fold, selected = [], None, []

        selected_ids = None
        if selected:
            all_ids = set(self.env[ASSET_MODEL].search(domain).ids)
            sel = set(int(i) for i in selected if isinstance(i, int)) & all_ids
            if sel and sel != all_ids:
                selected_ids = sel

        return {
            'domain': domain,
            'group_by': group_by,
            'fold': fold,
            'selected_ids': selected_ids,
        }

    # ------------------------------------------------------------------
    # Monetary format
    # ------------------------------------------------------------------
    def _get_monetary_display_settings(self):
        ctx = self.env.context
        fmt = str(ctx.get('monetary_format') or 'default').lower()
        if fmt not in MONETARY_FORMAT_DIVISORS:
            fmt = 'default'
        scaling = ctx.get('monetary_scaling')
        if scaling not in MONETARY_SCALINGS:
            scaling = self.env['ir.config_parameter'].sudo().get_param(
                MONETARY_SCALING_PARAM, 'fixed')
        return fmt, scaling

    def _format_monetary_value(self, val):
        fmt, scaling = self._get_monetary_display_settings()
        val = val or 0.0
        if fmt == 'default':
            return f'{val:,.2f}'
        info = MONETARY_FORMAT_DIVISORS[fmt]
        if scaling != 'fixed' and abs(val) < info['divisor']:
            return f'{val:,.2f}'
        return f"{val / info['divisor']:,.2f}{info['suffix']}"

    def _fmt_money(self, symbol, val):
        return f'{symbol or ""} {self._format_monetary_value(val)}'.strip()

    # ------------------------------------------------------------------
    # Grouping (read_group gives the same labels / order as the UI)
    # ------------------------------------------------------------------
    @staticmethod
    def _esc(value):
        return str(escape(value or ''))

    @staticmethod
    def _indent_style(depth):
        return f' padding-left:{5 + depth * 16}px;'

    def _read_group_label(self, spec, value):
        field = self.env[ASSET_MODEL]._fields[spec.split(':')[0]]
        if value in (False, None, ''):
            return 'None'
        if field.type in ('many2one', 'many2many'):
            try:
                return str(value[1])
            except (TypeError, IndexError):
                return str(value)
        if field.type == 'selection':
            sel = dict(field._description_selection(self.env))
            return str(sel.get(value, value))
        if field.type == 'boolean':
            return 'Yes' if value else 'No'
        return str(value)

    def _get_groups(self, domain, spec):
        Asset = self.env[ASSET_MODEL]
        groups = []
        for g in Asset.read_group(domain, ['__count'], [spec], lazy=True):
            sub_domain = g.get('__domain') or domain
            sub = Asset.search(sub_domain)
            if not sub:
                continue
            groups.append({
                'label': self._read_group_label(spec, g.get(spec)),
                'ids': sub.ids,
                'domain': sub_domain,
                'records': sub,
            })
        return groups

    @staticmethod
    def _labels_match(a, b):
        a, b = str(a or '').strip(), str(b or '').strip()
        if not a or not b:
            return False
        return a == b or a.endswith(b) or b.endswith(a) or a in b or b in a

    def _match_fold_node(self, sub_ids, nodes, label=None):
        """Match a fold node by record-id overlap first, then by label."""
        if not nodes or not isinstance(nodes, list):
            return None
        best, best_overlap = None, 0
        for node in nodes:
            overlap = len(set(node.get('ids') or []) & sub_ids)
            if overlap > best_overlap:
                best, best_overlap = node, overlap
        if best_overlap:
            return best
        if label:
            for node in nodes:
                if self._labels_match(node.get('label'), label):
                    return node
        return None

    def _order_groups_by_fold_nodes(self, groups, nodes):
        """Reorder groups like the UI (ids first, then label)."""
        if not nodes:
            return groups
        ordered, used = [], set()
        for node in nodes:
            node_ids = set(node.get('ids') or [])
            if not node_ids:
                continue
            best_idx, best_overlap = None, 0
            for idx, g in enumerate(groups):
                if idx in used:
                    continue
                overlap = len(set(g['ids']) & node_ids)
                if overlap > best_overlap:
                    best_idx, best_overlap = idx, overlap
            if best_idx is not None:
                ordered.append(groups[best_idx])
                used.add(best_idx)
        for node in nodes:
            for idx, g in enumerate(groups):
                if idx not in used and self._labels_match(g['label'], node.get('label')):
                    ordered.append(g)
                    used.add(idx)
                    break
        ordered += [g for idx, g in enumerate(groups) if idx not in used]
        return ordered

    def _render_groups(self, domain, group_specs, fold_nodes, row_fn, group_row_fn,
                       depth=0, selected_ids=None):
        """Recursively render the assets of `domain`.

        Returns (html, printed_records). Same rules as the Revenue
        Shortfall PDF:
            - Expanded group : only ticked assets (partial selection), the
                               group total follows what is printed; an
                               expanded group with nothing ticked is skipped.
            - Collapsed group: heading row only, totals of all its assets.
        """
        Asset = self.env[ASSET_MODEL]

        if not group_specs:
            records = Asset.search(domain)
            if selected_ids is not None:
                records = records.filtered(lambda r: r.id in selected_ids)
            return ''.join(row_fn(r, depth) for r in records), records

        groups = self._get_groups(domain, group_specs[0])
        any_expanded = fold_nodes is not None and any(
            n.get('expanded') and n.get('ids') for n in (fold_nodes or []))

        out, printed = '', Asset.browse()
        for g in self._order_groups_by_fold_nodes(groups, fold_nodes):
            if fold_nodes is None:
                expanded, child_nodes = True, None
            else:
                matched = self._match_fold_node(set(g['ids']), fold_nodes, label=g['label'])
                if matched is not None:
                    expanded = bool(matched.get('expanded'))
                    child_nodes = matched.get('children') or None
                else:
                    expanded, child_nodes = not any_expanded, None
                if expanded and child_nodes is None and len(group_specs) > 1:
                    # Expanded in the UI but sub-groups not captured:
                    # render them collapsed (= what Odoo shows by default).
                    child_nodes = []

            if expanded:
                child_html, child_printed = self._render_groups(
                    g['domain'], group_specs[1:], child_nodes,
                    row_fn, group_row_fn, depth + 1, selected_ids)
                if not child_printed:
                    continue
                out += group_row_fn(g['label'], child_printed, depth)
                out += child_html
                printed |= child_printed
            else:
                out += group_row_fn(g['label'], g['records'], depth)
                printed |= g['records']
        return out, printed

    # ------------------------------------------------------------------
    # Asset table
    # ------------------------------------------------------------------
    @staticmethod
    def _sum_assets(recs):
        return {
            'acquisition_cost': sum(recs.mapped('acquisition_cost')),
            'total_depreciated': sum(recs.mapped('total_depreciated')),
            'net_book_value': sum(recs.mapped('net_book_value')),
        }

    def _build_asset_table(self, state):
        """Return (table_html, printed_records)."""
        Asset = self.env[ASSET_MODEL]
        company_symbol = self.env.company.currency_id.symbol or ''
        state_labels = dict(Asset._fields['state']._description_selection(self.env))

        if not Asset.search_count(state['domain']):
            msg = ('No assets match the current filters.'
                   if state['domain'] else 'No assets found.')
            return (f'<p style="color:#888; font-size:12px; font-style:italic;">{msg}</p>',
                    Asset.browse())

        header_cells = ''.join(
            f'<th style="{TH_STYLE} width:{w}%;">{h}</th>' for h, w in COLUMNS)

        def amount_cells(vals, symbol):
            return (
                f'<td style="{TD_NUM_STYLE}">{self._fmt_money(symbol, vals["acquisition_cost"])}</td>'
                f'<td style="{TD_NUM_STYLE}">{self._fmt_money(symbol, vals["total_depreciated"])}</td>'
                f'<td style="{TD_NUM_STYLE}">{self._fmt_money(symbol, vals["net_book_value"])}</td>'
            )

        def row_fn(asset, depth=0):
            in_service = asset.in_service_date.strftime('%d/%m/%Y') if asset.in_service_date else ''
            return (
                f'<tr style="{DATA_ROW_STYLE}">'
                f'<td style="{TD_STYLE}{self._indent_style(depth)}">{self._esc(asset.code)}</td>'
                f'<td style="{TD_STYLE}">{self._esc(asset.name)}</td>'
                f'<td style="{TD_STYLE}">{self._esc(asset.category_id.display_name)}</td>'
                f'<td style="{TD_STYLE}">{self._esc(asset.classification_id.display_name)}</td>'
                f'<td style="{TD_CENTER_STYLE}">{in_service}</td>'
                f'{amount_cells(self._sum_assets(asset), asset.currency_id.symbol)}'
                f'<td style="{TD_CENTER_STYLE}">{self._esc(state_labels.get(asset.state, asset.state))}</td>'
                f'</tr>'
            )

        def group_row_fn(label, sub, depth):
            return (
                f'<tr style="{GROUP_ROW_STYLE}">'
                f'<td colspan="{LABEL_COLSPAN}" style="{TD_STYLE}{self._indent_style(depth)}">'
                f'{self._esc(label)} ({len(sub)})</td>'
                f'{amount_cells(self._sum_assets(sub), company_symbol)}'
                f'<td style="{TD_STYLE}"></td></tr>'
            )

        body, printed = self._render_groups(
            state['domain'], state['group_by'], state['fold'],
            row_fn, group_row_fn, selected_ids=state['selected_ids'])

        if not printed:
            return ('<p style="color:#888; font-size:12px; font-style:italic;">'
                    'No assets selected for printing.</p>', printed)

        total_row = (
            f'<tr style="{TOTAL_ROW_STYLE}">'
            f'<td colspan="{LABEL_COLSPAN}" style="{TD_STYLE}">Total ({len(printed)})</td>'
            f'{amount_cells(self._sum_assets(printed), company_symbol)}'
            f'<td style="{TD_STYLE}"></td></tr>'
        )
        html = f'''
        <div style="margin-top:10px; margin-bottom:10px;">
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
        return html, printed

    def _group_by_description(self, group_by):
        model_fields = self.env[ASSET_MODEL]._fields
        parts = []
        for spec in group_by:
            base, _sep, gran = spec.partition(':')
            label = model_fields[base].string or base
            if gran:
                label += f' ({GRANULARITY_LABELS.get(gran, gran)})'
            parts.append(label)
        return ' > '.join(parts)

    # ------------------------------------------------------------------
    # HTML template processing
    # ------------------------------------------------------------------
    @staticmethod
    def _placeholder_patterns(field_name):
        return [
            rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
            rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
            rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            rf'<t[^>]*t-field="object\.{field_name}"[^>]*/>',
        ]

    def _process_dynamic_placeholders(self, record, content):
        """Generic {{object.xxx}} replacement against the template record
        (e.g. {{object.company_id.name}}) - same as Revenue Shortfall."""
        if not content or not record:
            return content or ''

        def get_field_value(obj, field_path):
            try:
                current = obj.sudo()
                field = value = last_record = None
                parts = field_path.split('.')
                for i, part in enumerate(parts):
                    if not hasattr(current, '_fields') or part not in current._fields:
                        return ''
                    field = current._fields[part]
                    if i == len(parts) - 1:
                        last_record = current
                        value = current[part]
                        break
                    current = current[part][:1]
                if not field:
                    return ''
                if field.type == 'binary' and last_record:
                    return (f'<img src="/web/image/{last_record._name}/{last_record.id}/'
                            f'{field.name}" style="max-height:80px;"/>')
                if field.type == 'one2many':
                    return ''
                if field.type == 'monetary':
                    return self._format_monetary_value(value)
                if hasattr(value, '_name'):
                    return self._esc(', '.join(value.mapped('display_name')))
                if field.type == 'selection':
                    return self._esc(dict(field._description_selection(self.env)).get(value, value or ''))
                return self._esc(value if value not in (False, None) else '')
            except Exception as e:
                _logger.error("Asset Registry PDF: error reading %s: %s", field_path, e)
                return ''

        repl = lambda m: str(get_field_value(record, m.group(1).strip()))
        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', repl, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'<t\s+t-field="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'\{\{\s*object\.([^}]+)\s*\}\}', repl, content)
        return content

    def _build_content(self, template, state):
        table_html, printed = self._build_asset_table(state)
        totals = self._sum_assets(printed)
        symbol = self.env.company.currency_id.symbol or ''
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())

        values = {
            'asset_registry_content': table_html,
            'asset_count_content': str(len(printed)),
            'total_cost_content': self._fmt_money(symbol, totals['acquisition_cost']),
            'total_depreciated_content': self._fmt_money(symbol, totals['total_depreciated']),
            'total_nbv_content': self._fmt_money(symbol, totals['net_book_value']),
            'group_by_content': self._esc(self._group_by_description(state['group_by'])) or '-',
            'print_date_content': now.strftime('%d/%m/%Y %H:%M'),
            'printed_by_content': self._esc(self.env.user.name),
        }

        content = (template.report_content or '') if template else ''
        # Empty template (or text only) -> the table alone.
        if not re.sub(r'<[^>]+>|&nbsp;|\s', '', str(content)):
            return table_html

        content = str(content)
        if not any(re.search(p, content, flags=re.DOTALL)
                   for p in self._placeholder_patterns('asset_registry_content')):
            # Table placeholder missing -> append the table at the end.
            content += '{{object.asset_registry_content}}'

        for field_name in DYNAMIC_PLACEHOLDERS:
            html = values[field_name]
            for pattern in self._placeholder_patterns(field_name):
                content = re.sub(pattern, lambda _m, h=html: h, content, flags=re.DOTALL)

        return self._process_dynamic_placeholders(template, content)
