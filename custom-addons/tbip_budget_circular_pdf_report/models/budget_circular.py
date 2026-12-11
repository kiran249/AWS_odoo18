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
# Mirrors FORMAT_DIVISORS in tbip_monetary_formatter (monetary_field_patch.js)
# and MATRIX_FORMAT_DIVISORS in tbip_budget_plan_pdf_report.
# The selected format arrives in the report context (`monetary_format`) from
# circular_print_current_view.js, with the hidden `monetary_format` field on
# budget.circular as fallback. No K/M/B suffix is rendered on values; the
# scale is stated once via _get_monetary_format_note().
# ---------------------------------------------------------------------------

MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1},
    'k': {'divisor': 1000},
    'm': {'divisor': 1000000},
    'b': {'divisor': 1000000000},
}


class BudgetCircular(models.Model):
    _name = 'budget.circular'
    _inherit = ['budget.circular', 'pdf.template.mixin']

    # ------------------------------------------------------------------
    # Override general_instructions with sanitize=False so QWeb placeholder
    # tokens are not stripped by the ORM HTML sanitizer on save.
    # ------------------------------------------------------------------
    general_instructions = fields.Html(
        string='General Instructions',
        sanitize=False,
    )
    pdf_template_id = fields.Many2one('pdf.template',domain="[('model_id.model', '=', model_name)]")

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # circular_print_current_view.js and used by the PDF report.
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

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.circular'

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.general_instructions = self._normalise_template_html(rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        if not html: return html
        for p in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>', r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(p, '', html)
        return html.strip()

    @api.model_create_multi
    def create(self, vals_list):
        for v in vals_list:
            if v.get('pdf_template_id') and not v.get('general_instructions'):
                t = self.env['pdf.template'].browse(v['pdf_template_id'])
                v['general_instructions'] = self._normalise_template_html(t.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'general_instructions' not in vals:
            t = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['general_instructions'] = self._normalise_template_html(t.body_html) or ''
        return super().write(vals)

    # ------------------------------------------------------------------
    # "Print?" line selection
    #
    # include_in_circular_report lives on the annex LINE models (see
    # models/budget_circular_lines.py), not here. This is the single place
    # the flag is applied to a recordset, so every annex goes through the
    # same filter and no rendering logic is duplicated.
    #
    # The filter is a no-op on any model that does not carry the field —
    # Annex-2 (calendar_line_ids) now has a <field> in the form view via
    # tree_view_ref pointing to view_circular_calendar_line_list.
    # include_in_circular_report is on budget.circular.calendar.line.
    # Group By and fold/unfold are captured by the JS (calendar_line_ids
    # is now in CIRCULAR_FIELDS) and passed to _get_annex2_table_html.
    # ------------------------------------------------------------------

    PRINT_FLAG_FIELD = 'include_in_circular_report'

    def _filter_print_selected(self, records, group_fields=None):
        """Apply the Print? selection flag with three-state logic.

        When group_fields is set (Group By active): skip the filter entirely.
        The grouped renderer shows one aggregated summary row per group —
        filtering individual lines before grouping would drop entire org
        groups when only some of their children are unticked. The Print?
        flag is meaningful only in the flat (ungrouped) view.

        When NOT grouped (flat list):
        - None ticked   → return all records (fallback)
        - Some ticked   → return only the ticked records
        - All ticked    → return all records (same as no filter)
        """
        if not records:
            return records
        if self.PRINT_FLAG_FIELD not in records._fields:
            return records
        # Skip filter when grouped — avoids losing org groups
        if group_fields:
            return records
        selected = records.filtered(lambda r: r[self.PRINT_FLAG_FIELD])
        # None ticked or all ticked → print everything
        if not selected or len(selected) == len(records):
            return records
        # Partial selection → print only the ticked ones
        return selected

    def _get_print_selected_ids(self, records):
        """Return the set of ticked (Print?) record IDs for a partial selection.

        Three-state logic:
            - None ticked -> None  (print everything)
            - All ticked  -> None  (print everything)
            - Some ticked -> set() of ticked IDs (print only those)

        Used for both flat and grouped annexes. For grouped annexes the
        selection is applied inside the group renderers
        (_render_tier1_grouped / _render_group_rows), so Group By no longer
        ignores the Print? ticks.
        """
        if not records or self.PRINT_FLAG_FIELD not in records._fields:
            return None
        selected = records.filtered(lambda r: r[self.PRINT_FLAG_FIELD])
        if not selected or len(selected) == len(records):
            return None
        return set(selected.ids)

    # ------------------------------------------------------------------
    # Dynamic placeholder processing
    # ------------------------------------------------------------------


    # -----------------------------------------------------------------------
    # Live view state helpers (same mechanism as tbip_budget_statement_pdf_report)
    # -----------------------------------------------------------------------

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
        return [g.split(':')[0] for g in group_by if g.split(':')[0] in line_fields]

    def _get_view_state(self, o2m_field, records):
        """Return (records, group_fields, fold_nodes) from injected context.

        For circular annexes the records come from _get_annex_lines (a search),
        not from self[o2m_field]. We apply the context domain on top of those
        already-fetched records and read groupby/fold for this field name.
        """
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

    def _match_fold_node(self, sub_ids, nodes, label=None):
        """Match a fold node by ID overlap first, then by label as fallback."""
        if not nodes:
            return None
        # Try ID-based match first (works for expanded groups that have ids[])
        best, best_overlap = None, 0
        for node in nodes:
            node_ids = set(node.get('ids') or [])
            overlap = len(node_ids & sub_ids)
            if overlap > best_overlap:
                best_overlap, best = overlap, node
        if best_overlap:
            return best
        # ID match failed (collapsed group has ids=[]).
        # Try label-based match as fallback.
        if label:
            label_str = str(label).strip()
            for node in nodes:
                node_label = str(node.get('label') or '').strip()
                if node_label and (
                    node_label == label_str or
                    label_str.endswith(node_label) or
                    node_label.endswith(label_str) or
                    node_label in label_str or
                    label_str in node_label
                ):
                    return node
        return None

    def _order_groups_by_fold_nodes(self, groups, nodes):
        """
        Reorder groups according to the exact order captured from the UI.

        `nodes` is generated from the Budget Matrix DOM, so its order represents
        the order currently visible to the user.

        Matching priority:
            1. Record IDs
            2. Group label

        Any group that cannot be matched is appended at the end using the
        original backend order.
        """
        if not nodes:
            return list(groups.values())

        ordered = []
        used_keys = set()

        # --------------------------------------------------------------
        # 1. Try to match groups using record IDs.
        # --------------------------------------------------------------
        for node in nodes:
            node_ids = set(node.get('ids') or [])

            if not node_ids:
                continue

            best_key = None
            best_overlap = 0

            for key, data in groups.items():
                if key in used_keys:
                    continue

                group_ids = set(data.get('ids') or [])
                overlap = len(group_ids & node_ids)

                if overlap > best_overlap:
                    best_overlap = overlap
                    best_key = key

            if best_key is not None and best_overlap:
                ordered.append(groups[best_key])
                used_keys.add(best_key)

        # --------------------------------------------------------------
        # 2. For collapsed groups, IDs may not be available.
        #    Match using the displayed label.
        # --------------------------------------------------------------
        for node in nodes:
            node_label = str(node.get('label') or '').strip()

            if not node_label:
                continue

            # Already matched through IDs?
            matched = False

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
                    matched = True
                    break

            if matched:
                continue

        # --------------------------------------------------------------
        # 3. Append anything that could not be matched.
        # --------------------------------------------------------------
        for key, data in groups.items():
            if key not in used_keys:
                ordered.append(data)

        return ordered

    def _render_group_rows(
            self,
            recs,
            fields_list,
            row_fn,
            col_count,
            td_style,
            depth=0,
            nodes=None,
            selected_ids=None,
    ):
        """
        Recursively render grouped rows while preserving the exact UI order.

        The Budget Matrix UI provides `nodes` in DOM order. We use that order
        instead of the backend/search order.

        Fold behaviour:
            - expanded=True  -> render children
            - expanded=False -> render only the group header
            - unmatched group + another group expanded -> treat as collapsed
            - no fold information -> render expanded

        Print? behaviour (selected_ids not None = partial selection):
            - expanded group : only ticked lines are printed; a group with
                               nothing ticked beneath it is skipped
            - collapsed group: header only, exactly as shown in the UI
        """

        def _level(recs, fields_list, depth, nodes):
            """Return (html, printed_records) for one grouping level."""
            empty = recs[:0]

            # ----------------------------------------------------------
            # Leaf level: plain rows, filtered by the Print? selection.
            # ----------------------------------------------------------
            if not fields_list:
                if selected_ids is not None:
                    recs = recs.filtered(lambda r: r.id in selected_ids)
                return "".join(row_fn(r, depth) for r in recs), recs

            field = fields_list[0]

            field_obj = recs._fields.get(field)
            field_label = field_obj.string if field_obj else field

            # ----------------------------------------------------------
            # Build groups while preserving backend order initially.
            # The actual UI order is applied below using fold_nodes.
            # ----------------------------------------------------------
            groups = OrderedDict()

            for r in recs:
                val = r[field]

                if hasattr(val, '_name'):
                    key = val.id if val else False
                    label = val.display_name if val else self.env._('Undefined')

                elif val in (False, None, ''):
                    key = False
                    label = self.env._('Undefined')

                else:
                    fdef = r._fields.get(field)

                    if fdef and fdef.type == 'selection':
                        sel = dict(fdef._description_selection(r.env))
                        key = val
                        label = sel.get(val, str(val))
                    else:
                        key = val
                        label = str(val)

                if key not in groups:
                    groups[key] = {
                        'label': label,
                        'ids': [],
                    }

                groups[key]['ids'].append(r.id)

            # ----------------------------------------------------------
            # IMPORTANT:
            # Reorder according to the UI DOM order.
            # ----------------------------------------------------------
            ordered_groups = self._order_groups_by_fold_nodes(
                groups,
                nodes
            )

            out = ""
            printed = empty

            for data in ordered_groups:

                ids = set(data['ids'])

                sub = recs.filtered(
                    lambda r, ids=ids: r.id in ids
                )

                indent = depth * 15

                label_text = data["label"]

                # ------------------------------------------------------
                # Group header
                # ------------------------------------------------------
                header = (
                    f'<tr>'
                    f'<td colspan="{col_count}" '
                    f'style="{td_style} '
                    f'padding-left:{5 + indent}px; '
                    f'font-weight:bold;">'
                    f'{field_label} : {label_text}'
                    f'</td>'
                    f'</tr>'
                )

                # ------------------------------------------------------
                # Determine expand/collapse state.
                # ------------------------------------------------------
                if not nodes:
                    expanded = True
                    child_nodes = None

                else:
                    matched = self._match_fold_node(
                        ids,
                        nodes,
                        label=label_text
                    )

                    if matched is not None:
                        expanded = bool(
                            matched.get('expanded')
                        )

                        child_nodes = matched.get(
                            'children'
                        )

                    else:
                        # If we have fold information but this group was
                        # not matched, preserve the existing fallback logic.
                        any_expanded = any(
                            n.get('expanded')
                            for n in nodes
                        )

                        expanded = not any_expanded
                        child_nodes = None

                # ------------------------------------------------------
                # Render children only when expanded.
                # ------------------------------------------------------
                if expanded:
                    child_html, child_printed = _level(
                        sub,
                        fields_list[1:],
                        depth + 1,
                        child_nodes,
                    )
                    if not child_printed:
                        # Nothing ticked inside this group -> skip it.
                        continue
                    out += header + child_html
                    printed |= child_printed
                else:
                    out += header
                    printed |= sub

            return out, printed

        return _level(recs, fields_list, depth, nodes)[0]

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
                # Monetary header fields ({{object.amount_x}}) follow the
                # same K / M / B display format as the annex tables.
                if field.type == 'monetary':
                    return self._format_monetary_value(value)
                if hasattr(value, 'display_name'):
                    return value.display_name or ''
                if isinstance(value, (list, tuple)):
                    return ', '.join([
                        getattr(x, 'display_name', getattr(x, 'name', ''))
                        for x in value
                    ])
                return str(value if value is not None else '')
            except Exception as e:
                _logger.error("Error getting field value for %s: %s", field_path, e)
                return ''

        content = re.sub(
            r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>',
            lambda m: str(get_field_value(record_object, m.group(1).strip())),
            content, flags=re.DOTALL,
        )
        content = re.sub(
            r'<t\s+t-field="object\.([^"]+)"\s*/>',
            lambda m: str(get_field_value(record_object, m.group(1).strip())),
            content,
        )
        content = re.sub(
            r'\{\{\s*object\.([^}]+)\s*\}\}',
            lambda m: str(get_field_value(record_object, m.group(1).strip())),
            content,
        )
        return content

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def _table_styles(self):
        return (
            "border:1px solid #999; padding:2px 3px; background:#d9d9d9; font-weight:bold; font-size:8px; text-align:center; word-wrap:break-word; overflow-wrap:break-word; white-space:normal;",
            "border:1px solid #ccc; padding:2px 3px; font-size:9px; text-align:right; word-wrap:break-word; white-space:nowrap;",
            "border:1px solid #ccc; padding:2px 3px; font-size:9px; text-align:left; word-wrap:break-word;",
        )

    def action_sync_monetary_format(self, monetary_format):
        """
        Called from circular_print_current_view.js (in the background) when
        the global monetary format dropdown changes, so the hidden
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
        """Scale note shown above the monetary annex tables. Empty for Default."""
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
            f'<div style="text-align:right; font-size:9px; font-style:italic; '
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
        """All PDF amounts go through here (Revenue / Expenditure detail
        rows, group rows and Total rows): selected K / M / B format."""
        try:
            return self._format_monetary_value(float(val or 0))
        except Exception:
            return "0.00"

    @staticmethod
    def _seg(obj, field):
        val = getattr(obj, field, False)
        return val.display_name if val else ''

    # ------------------------------------------------------------------
    # Helper: Annex-Revenue / Annex-Expenditure
    # Renders budget.ceiling.tier1.detail records
    # ------------------------------------------------------------------
    def _render_tier1_grouped(
            self,
            detail_lines,
            group_fields,
            active_segs,
            col_count,
            td,
            tdl,
            fold_nodes=None,
            row_fn=None,
            selected_ids=None,
            return_printed=False,
    ):
        """
        Render tier1 detail lines grouped by group_fields.

        The group order follows the exact order captured from the
        Budget Matrix UI.

        Expand/collapse also follows the live UI state.

        Print? behaviour (selected_ids not None = partial selection):
            - expanded group : only ticked lines are printed, and the group
                               totals follow what is printed beneath it; a
                               group with nothing ticked is skipped
            - collapsed group: summary row with the totals of all its lines
                               (same as what the user sees in the UI)

        return_printed=True returns (html, printed_records) so the caller can
        build the TOTAL row from exactly what was printed.
        """

        AMOUNT_FIELDS = [
            'planned_amount',
            'variance',

            'planned_amount_current',
            'planned_central_amount',
            'planned_local_amount',

            'projected_amount_fy1',
            'projected_central_amount_fy1',
            'projected_local_amount_fy1',

            'projected_amount_fy2',
            'projected_central_amount_fy2',
            'projected_local_amount_fy2',
        ]

        def _group_label(r, field):

            val = r[field]

            if hasattr(val, '_name'):
                return (
                    val.id if val else False,
                    val.display_name if val else self.env._('Undefined')
                )

            if val in (False, None, ''):
                return (
                    False,
                    self.env._('Undefined')
                )

            fdef = r._fields.get(field)

            if fdef and fdef.type == 'selection':
                sel = dict(
                    fdef._description_selection(r.env)
                )

                return (
                    val,
                    sel.get(val, str(val))
                )

            return (
                val,
                str(val)
            )

        def _sum_amounts(recs):

            totals = {
                f: 0.0
                for f in AMOUNT_FIELDS
            }

            for r in recs:

                for f in AMOUNT_FIELDS:
                    totals[f] += (
                            getattr(r, f, 0) or 0
                    )

            return totals

        def _render_level(
                recs,
                remaining_fields,
                depth,
                nodes
        ):
            """Return (html, printed_records) for one grouping level."""

            empty = recs[:0]

            # ----------------------------------------------------------
            # Leaf level: plain rows, filtered by the Print? selection.
            # ----------------------------------------------------------
            if not remaining_fields:

                if selected_ids is not None:
                    recs = recs.filtered(
                        lambda r: r.id in selected_ids
                    )

                if row_fn:
                    return "".join(
                        row_fn(r, depth)
                        for r in recs
                    ), recs

                return "", recs

            field = remaining_fields[0]

            # ----------------------------------------------------------
            # Build groups.
            # ----------------------------------------------------------
            groups = OrderedDict()

            for r in recs:

                key, label = _group_label(
                    r,
                    field
                )

                if key not in groups:
                    groups[key] = {
                        'label': label,
                        'ids': [],
                    }

                groups[key]['ids'].append(
                    r.id
                )

            # ----------------------------------------------------------
            # IMPORTANT:
            # Use the exact order from the UI.
            # ----------------------------------------------------------
            ordered_groups = (
                self._order_groups_by_fold_nodes(
                    groups,
                    nodes
                )
            )

            out = ""
            printed = empty

            indent = depth * 20

            # ----------------------------------------------------------
            # Render each group in UI order.
            # ----------------------------------------------------------
            for data in ordered_groups:

                ids = set(
                    data['ids']
                )

                sub = recs.filtered(
                    lambda r, ids=ids:
                    r.id in ids
                )

                label_text = data['label']

                # ------------------------------------------------------
                # Determine fold state (BEFORE the summary row, so the
                # totals can follow the Print? selection).
                # ------------------------------------------------------
                if not nodes:

                    expanded = True
                    child_nodes = None

                else:

                    matched = self._match_fold_node(
                        ids,
                        nodes,
                        label=label_text
                    )

                    if matched is not None:

                        expanded = bool(
                            matched.get('expanded')
                        )

                        child_nodes = matched.get(
                            'children'
                        )

                    else:

                        any_expanded = any(
                            n.get('expanded')
                            for n in nodes
                        )

                        expanded = not any_expanded

                        child_nodes = None

                # ------------------------------------------------------
                # Children first (when expanded) so we know what is
                # printed beneath this group.
                # ------------------------------------------------------
                if expanded:

                    child_html, child_printed = _render_level(
                        sub,
                        remaining_fields[1:],
                        depth + 1,
                        child_nodes
                    )

                    if not child_printed:
                        # Nothing ticked inside this group -> skip it.
                        continue

                    total_src = child_printed

                else:

                    child_html = ""
                    total_src = sub

                totals = _sum_amounts(
                    total_src
                )

                n_text_cols = (
                        2 + len(active_segs)
                )

                blank_cols = ''.join(
                    f'<td style="{tdl}"></td>'
                    for _ in range(n_text_cols)
                )

                # ------------------------------------------------------
                # Group summary row
                # ------------------------------------------------------
                out += (
                    f'<tr style="font-weight:bold;">'

                    f'<td style="{tdl} '
                    f'padding-left:{5 + indent}px;">'
                    f'{label_text}'
                    f'</td>'

                    f'{blank_cols}'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["planned_amount"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["variance"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["planned_amount_current"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["planned_central_amount"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["planned_local_amount"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["projected_amount_fy1"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["projected_central_amount_fy1"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["projected_local_amount_fy1"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["projected_amount_fy2"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["projected_central_amount_fy2"])}'
                    f'</td>'

                    f'<td style="{td}">'
                    f'{self._fmt(totals["projected_local_amount_fy2"])}'
                    f'</td>'

                    f'</tr>'
                )

                out += child_html
                printed |= total_src

            return out, printed

        html, printed = _render_level(
            detail_lines,
            group_fields,
            0,
            fold_nodes
        )

        if return_printed:
            return html, printed

        return html


    def _get_tier1_detail_table_html(self, detail_lines, title, o2m_field=None, group_fields=None, fold_nodes=None, selected_ids=None):
        """
        Render budget.ceiling.tier1.detail records — matches the Annex-Revenue /
        Annex-Expenditure tab columns exactly including all active segment columns.

        Fixed columns : Organization (seg1) | Budget Year | Ceiling Type
        Optional segs : segment2..10 — only rendered if any row has a value
        Amount columns: Proposed Amt | Variance | FY Total/Central/Local |
                        FY+1 Total/Central/Local | FY+2 Total/Central/Local

        selected_ids : Print? partial selection (see _get_print_selected_ids),
                       applied inside the grouped renderer when Group By is on.
        """
        if not detail_lines:
            return f'<p style="font-style:italic; color:#888; font-size:10px; margin:10px 0;">{self.env._("No data available.")}</p>'

        th, td, tdl = self._table_styles()

        first = detail_lines[0]
        label_fy  = getattr(first, 'label_planned_amount_current', None) or self.env._('FY')
        label_fy1 = getattr(first, 'label_projected_amount_fy1', None) or self.env._('FY+1')
        label_fy2 = getattr(first, 'label_projected_amount_fy2', None) or self.env._('FY+2')

        # ── Detect which segment2..10 have at least one non-empty value ──────
        # segment1 is always shown as "Organization"
        # segment2..10 labels come from the analytic plan name on the company
        # (same logic as get_views mixin) — we use the field string as fallback
        OPTIONAL_SEGS = ['segment2', 'segment3', 'segment4', 'segment5',
                         'segment6', 'segment7', 'segment8', 'segment9', 'segment10']

        # Resolve display labels for each segment from analytic plan names
        seg_labels = {}
        try:
            company = self.env.company
            for plan in company.allowed_analytic_plan_ids:
                seg = getattr(plan, 'segments', None)
                if seg and seg in OPTIONAL_SEGS:
                    seg_labels[seg] = plan.name
        except Exception:
            pass

        # Only include segments that have data in at least one row
        active_segs = []
        for seg in OPTIONAL_SEGS:
            if any(getattr(det, seg, False) for det in detail_lines):
                active_segs.append(seg)

        def seg_label(seg):
            return seg_labels.get(seg, seg.capitalize())

        # colspan for TOTAL row: org + fy + ct + active segments
        total_colspan = 3 + len(active_segs)

        lbl_total   = self.env._('Total')
        lbl_central = self.env._('Central')
        lbl_local   = self.env._('Local')

        html = f"""
        <div style="margin-bottom:0; page-break-inside:avoid; page-break-after:always;">
        {self._get_monetary_format_note_html()}
        <table style="width:100%; border-collapse:collapse; font-size:9px;" border="1">
            <thead>
                <tr>
                    <th rowspan="2" style="{th}">{self.env._('Organization')}</th>
                    <th rowspan="2" style="{th}">{self.env._('Budget Year')}</th>
                    <th rowspan="2" style="{th}">{self.env._('Ceiling Type')}</th>"""

        for seg in active_segs:
            html += f'<th rowspan="2" style="{th}">{seg_label(seg)}</th>'

        html += f"""
                    <th rowspan="2" style="{th}">{self.env._('Proposed Amt')}</th>
                    <th rowspan="2" style="{th}">{self.env._('Variance')}</th>
                    <th colspan="3" style="{th}">{label_fy}</th>
                    <th colspan="3" style="{th}">{label_fy1}</th>
                    <th colspan="3" style="{th}">{label_fy2}</th>
                </tr>
                <tr>
                    <th style="{th}">{lbl_total}</th><th style="{th}">{lbl_central}</th><th style="{th}">{lbl_local}</th>
                    <th style="{th}">{lbl_total}</th><th style="{th}">{lbl_central}</th><th style="{th}">{lbl_local}</th>
                    <th style="{th}">{lbl_total}</th><th style="{th}">{lbl_central}</th><th style="{th}">{lbl_local}</th>
                </tr>
            </thead>
            <tbody>
        """

        totals = {f: 0.0 for f in [
            'planned_amount', 'variance',
            'planned_amount_current', 'planned_central_amount', 'planned_local_amount',
            'projected_amount_fy1', 'projected_central_amount_fy1', 'projected_local_amount_fy1',
            'projected_amount_fy2', 'projected_central_amount_fy2', 'projected_local_amount_fy2',
        ]}

        # Fixed col count: org + fy + ct + active_segs + 11 amount cols
        _col_count = 3 + len(active_segs) + 11

        def row_fn(det, depth=0):
            indent = depth * 15
            org      = self._seg(det, 'segment1')
            fy_lbl   = det.fiscal_year_id.display_name if det.fiscal_year_id else ''
            ct       = det.budget_ceiling_type_id.display_name if det.budget_ceiling_type_id else ''
            seg_tds  = "".join(f'<td style="{tdl}">{self._seg(det, seg)}</td>' for seg in active_segs)
            return (f'<tr>'
                    f'<td style="{tdl} padding-left:{5+indent}px;">{org}</td>'
                    f'<td style="{tdl}">{fy_lbl}</td>'
                    f'<td style="{tdl}">{ct}</td>'
                    f'{seg_tds}'
                    f'<td style="{td}">{self._fmt(det.planned_amount)}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "variance", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "planned_amount_current", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "planned_central_amount", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "planned_local_amount", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "projected_amount_fy1", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "projected_central_amount_fy1", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "projected_local_amount_fy1", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "projected_amount_fy2", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "projected_central_amount_fy2", 0))}</td>'
                    f'<td style="{td}">{self._fmt(getattr(det, "projected_local_amount_fy2", 0))}</td>'
                    f'</tr>')

        if group_fields:
            body, total_src = self._render_tier1_grouped(
                detail_lines, group_fields, active_segs, _col_count, td, tdl,
                fold_nodes=fold_nodes, row_fn=row_fn,
                selected_ids=selected_ids, return_printed=True,
            )
        else:
            # Flat table: detail_lines are already Print?-filtered by the caller.
            body = "".join(row_fn(det) for det in detail_lines)
            total_src = detail_lines

        # TOTAL row follows exactly what is printed (all lines when nothing /
        # everything is ticked).
        for det in total_src:
            for f in totals:
                totals[f] += getattr(det, f, 0) or 0

        html += body
        html += f"""
            <tr style="font-weight:bold; background:#f0f0f0;">
                <td style="{tdl}" colspan="{total_colspan}">{self.env._('TOTAL')}</td>
                <td style="{td}">{self._fmt(totals['planned_amount'])}</td>
                <td style="{td}">{self._fmt(totals['variance'])}</td>
                <td style="{td}">{self._fmt(totals['planned_amount_current'])}</td>
                <td style="{td}">{self._fmt(totals['planned_central_amount'])}</td>
                <td style="{td}">{self._fmt(totals['planned_local_amount'])}</td>
                <td style="{td}">{self._fmt(totals['projected_amount_fy1'])}</td>
                <td style="{td}">{self._fmt(totals['projected_central_amount_fy1'])}</td>
                <td style="{td}">{self._fmt(totals['projected_local_amount_fy1'])}</td>
                <td style="{td}">{self._fmt(totals['projected_amount_fy2'])}</td>
                <td style="{td}">{self._fmt(totals['projected_central_amount_fy2'])}</td>
                <td style="{td}">{self._fmt(totals['projected_local_amount_fy2'])}</td>
            </tr>
        </tbody></table></div>
        """
        return html

    # ------------------------------------------------------------------
    # Helper: Annex-2 — mail.activity records linked to this circular
    # mail.activity is always present (core mail module).
    # Columns: # | Activity | Start Date | Due Date | Responsible
    # ------------------------------------------------------------------

    def _get_annex2_table_html(self, lines, title, o2m_field=None, group_fields=None, fold_nodes=None, selected_ids=None):
        """
        Render budget.circular.calendar.line records — matches exactly the
        Annex-2 tab columns: Sequence | Activity | Start Date | Due Date | Responsible
        Fields: sequence, operation, start_date, deadline_date, resposible_user_id
        """
        if not lines:
            return f'<p style="font-style:italic; color:#888; font-size:10px; margin:10px 0;">{self.env._("No data available.")}</p>'

        th, td, tdl = self._table_styles()

        html = f"""
        <div style="margin-bottom:0; page-break-inside:avoid; page-break-after:always;">
        <table style="width:100%; border-collapse:collapse; font-size:9px;" border="1">
            <thead>
                <tr>
                    <th style="{th}">{self.env._('Sequence')}</th>
                    <th style="{th}">{self.env._('Activity')}</th>
                    <th style="{th}">{self.env._('Start Date')}</th>
                    <th style="{th}">{self.env._('Due Date')}</th>
                    <th style="{th}">{self.env._('Responsible')}</th>
                </tr>
            </thead>
            <tbody>
        """

        def row_fn(line, depth=0):
            indent = depth * 15
            seq         = getattr(line, 'sequence', '') or ''
            operation   = getattr(line, 'operation', '') or ''
            start_date  = line.start_date.strftime('%d/%m/%Y %H:%M:%S') if getattr(line, 'start_date', False) else ''
            due_date    = line.deadline_date.strftime('%d/%m/%Y %H:%M:%S') if getattr(line, 'deadline_date', False) else ''
            responsible = line.resposible_user_id.name if getattr(line, 'resposible_user_id', False) else ''
            return (f'<tr>'
                    f'<td style="{td} padding-left:{5+indent}px;">{seq}</td>'
                    f'<td style="{tdl}">{operation}</td>'
                    f'<td style="{td}">{start_date}</td>'
                    f'<td style="{td}">{due_date}</td>'
                    f'<td style="{tdl}">{responsible}</td>'
                    f'</tr>')

        if group_fields:
            html += self._render_group_rows(lines, group_fields, row_fn, 5, tdl, 0, fold_nodes,
                                            selected_ids=selected_ids)
        else:
            for line in lines:
                html += row_fn(line)
        html += "</tbody></table></div>"
        return html

    # ------------------------------------------------------------------
    # Helper: Annex-3 — document_record_ids
    # ------------------------------------------------------------------

    def _get_annex3_table_html(self, rec, title, o2m_field=None, group_fields=None,
                               fold_nodes=None, docs=None, selected_ids=None):
        """
        Render document_record_ids — matches exactly the Annex-3 tab columns:
        # | Document | Description | Required | File Type | Document File |
        Expiry Date | Min. Validity Days | Expires In (Days)

        `docs` is the already view-state-resolved and Print?-filtered
        recordset passed in by _process_circular_content. It stays optional
        so any existing caller that omits it keeps the original behaviour of
        reading document_record_ids straight off the record.
        """
        if docs is None:
            docs = getattr(rec, 'document_record_ids', False)
        if not docs:
            return f'<p style="font-style:italic; color:#888; font-size:10px; margin:10px 0;">{self.env._("No data available.")}</p>'

        th, td, tdl = self._table_styles()

        html = f"""
        <div style="margin-bottom:0; page-break-inside:avoid;">
        <table style="width:100%; border-collapse:collapse; font-size:9px;" border="1">
            <thead>
                <tr>
                    <th style="{th}">#</th>
                    <th style="{th}">{self.env._('Document')}</th>
                    <th style="{th}">{self.env._('Description')}</th>
                    <th style="{th}">{self.env._('Required')}</th>
                    <th style="{th}">{self.env._('File Type')}</th>
                    <th style="{th}">{self.env._('Document File')}</th>
                    <th style="{th}">{self.env._('Expiry Date')}</th>
                    <th style="{th}">{self.env._('Min. Validity Days')}</th>
                    <th style="{th}">{self.env._('Expires In (Days)')}</th>
                </tr>
            </thead>
            <tbody>
        """

        def row_fn(doc, depth=0):
            indent        = depth * 15
            seq           = getattr(doc, 'sequence', '') or ''
            doc_name      = doc.document_id.display_name if getattr(doc, 'document_id', False) else ''
            description   = getattr(doc, 'description', '') or ''
            required      = self.env._('Yes') if getattr(doc, 'required', False) else self.env._('No')
            file_type     = getattr(doc, 'file_type', '') or ''
            file_name     = getattr(doc, 'file_name', '') or ''
            expiry_date   = doc.expiry_date.strftime('%d/%m/%Y') if getattr(doc, 'expiry_date', False) else ''
            validity_days = str(getattr(doc, 'validity_days', '') or '')
            expires_in    = str(getattr(doc, 'expires_in', '') or '')
            return (f'<tr>'
                    f'<td style="{td} padding-left:{5+indent}px;">{seq}</td>'
                    f'<td style="{tdl}">{doc_name}</td>'
                    f'<td style="{tdl}">{description}</td>'
                    f'<td style="{td}">{required}</td>'
                    f'<td style="{td}">{file_type}</td>'
                    f'<td style="{tdl}">{file_name}</td>'
                    f'<td style="{td}">{expiry_date}</td>'
                    f'<td style="{td}">{validity_days}</td>'
                    f'<td style="{td}">{expires_in}</td>'
                    f'</tr>')

        if group_fields:
            html += self._render_group_rows(docs, group_fields, row_fn, 9, tdl, 0, fold_nodes,
                                            selected_ids=selected_ids)
        else:
            for doc in docs:
                html += row_fn(doc)
        html += "</tbody></table></div>"
        return html

    # ------------------------------------------------------------------
    # Char placeholder fields — appear in the dynamic placeholder picker
    # ------------------------------------------------------------------
    annex_revenue_content     = fields.Char(string="Annex Revenue")
    annex_expenditure_content = fields.Char(string="Annex Expenditure")
    annex_2_content           = fields.Char(string="Annex 2 (Activities)")
    annex_3_content           = fields.Char(string="Annex 3 (Documents)")

    _ANNEX_TO_SOURCE = {
        'annex_revenue_content':     ('revenue_detail_ids',     '_get_tier1_detail_table_html', 'Annex — Revenue Targets'),
        'annex_expenditure_content': ('expenditure_detail_ids', '_get_tier1_detail_table_html', 'Annex — Expenditure Ceilings'),
        # Annex-2: budget.circular.calendar.line records (custom model, fetched via calendar_line_ids)
        'annex_2_content':           ('calendar_line_ids',      '_get_annex2_table_html',       'Annex 2 — Calendar Activities'),
        # Annex-3: document_record_ids — handled separately
        'annex_3_content':           ('document_record_ids',    '_get_annex3_table_html',       'Annex 3 — Supporting Documents'),
    }

    def _get_annex_lines(self, rec, o2m_field):
        REVENUE_TYPES     = ['tax', 'non_tax', 'centrally_managed']
        EXPENDITURE_TYPES = ['recurrent_expenditure', 'capital_expenditure', 'centrally_managed_expenses']

        DOMAIN_MAP = {
            'revenue_line_ids':       [('circular_id', '=', rec.id), ('ceiling_type', 'in', REVENUE_TYPES)],
            'expenditure_line_ids':   [('circular_id', '=', rec.id), ('ceiling_type', 'in', EXPENDITURE_TYPES)],
            # ceiling_type_code is a related field on budget.ceiling.tier1.detail
            # pointing to budget_ceiling_type_id.type — same values as REVENUE/EXPENDITURE_TYPES
            'revenue_detail_ids':     [('budget_circular_id', '=', rec.id), ('ceiling_type_code', 'in', REVENUE_TYPES)],
            'expenditure_detail_ids': [('budget_circular_id', '=', rec.id), ('ceiling_type_code', 'in', EXPENDITURE_TYPES)],
            # Annex-2: calendar_line_ids — linked via circular_id on the custom calendar line model
            'calendar_line_ids':      [('circular_id', '=', rec.id)],
        }
        MODEL_MAP = {
            'revenue_line_ids':       'budget.circular.line',
            'expenditure_line_ids':   'budget.circular.line',
            'revenue_detail_ids':     'budget.ceiling.tier1.detail',
            'expenditure_detail_ids': 'budget.ceiling.tier1.detail',
            'calendar_line_ids':      'budget.circular.calendar.line',
        }
        domain = DOMAIN_MAP.get(o2m_field)
        model  = MODEL_MAP.get(o2m_field)
        if not domain or not model:
            return self.env['budget.circular.line'].browse()
        try:
            # For calendar_line_ids: resolve the actual comodel from the field definition
            # rather than hardcoding, in case the model name differs across environments
            if o2m_field == 'calendar_line_ids':
                field_def = self.env['budget.circular']._fields.get('calendar_line_ids')
                if field_def and hasattr(field_def, 'comodel_name'):
                    model = field_def.comodel_name
                    _logger.debug("_get_annex_lines: resolved comodel for calendar_line_ids → %s", model)
                    # Per-ordinator filter (set by action_notify_ordinators)
            filter_segment1_ids = self.env.context.get('filter_segment1_ids')
            if filter_segment1_ids and o2m_field in ('revenue_detail_ids', 'expenditure_detail_ids',
                                                    'revenue_line_ids', 'expenditure_line_ids'):
                domain = domain + [('segment1', 'in', list(filter_segment1_ids))]
            result = self.env[model].sudo().search(domain)
            _logger.debug(
                "_get_annex_lines: o2m_field=%s found=%d records",
                o2m_field,
                len(result),
            )

            # IMPORTANT:
            # Do NOT sort these records in the backend.
            # The PDF order must come from the live Budget Matrix UI
            # through report_line_fold and _order_groups_by_fold_nodes().
            return result
        except Exception as e:
            _logger.warning("_get_annex_lines: failed for o2m_field=%s model=%s: %s", o2m_field, model, e)
            return self.env['budget.circular.line'].browse()

    def _process_circular_content(self):
        self.ensure_one()
        rec = self.sudo()
        content = rec.general_instructions or ''

        for field_name, annex_def in self._ANNEX_TO_SOURCE.items():
            try:
                # Support both 2-tuple (legacy) and 3-tuple (o2m_field, method, title)
                if len(annex_def) == 3:
                    o2m_field, table_method, title = annex_def
                else:
                    o2m_field, table_method = annex_def
                    title = field_name

                # Order:
                #   1. fetch the annex records (existing logic)
                #   2. apply the live search domain  ) _get_view_state,
                #   3. read the group-by fields      ) which is still the
                #   4. read the fold/unfold tree     ) only source of truth
                #   5. read the Print? ticks (partial selection -> ids)
                #      - flat annex   : drop unticked lines right here
                #      - grouped annex: the group renderer drops them per
                #                       expanded group (collapsed groups
                #                       print as shown in the UI)
                #   6. hand the survivors to the existing renderer
                if field_name == 'annex_3_content':
                    docs = getattr(rec, 'document_record_ids', self.env['budget.circular.line'].browse())
                    gf, fn = [], None
                    if docs:
                        docs, gf, fn = self._get_view_state('document_record_ids', docs)
                    selected_ids = self._get_print_selected_ids(docs)
                    if not gf and selected_ids is not None:
                        docs = docs.filtered(lambda r: r.id in selected_ids)
                    html = self._get_annex3_table_html(
                        rec, title, 'document_record_ids', gf, fn, docs,
                        selected_ids=selected_ids,
                    )
                else:
                    lines = self._get_annex_lines(rec, o2m_field)
                    gf, fn = [], None
                    if lines:
                        lines, gf, fn = self._get_view_state(o2m_field, lines)
                    selected_ids = self._get_print_selected_ids(lines)
                    if not gf and selected_ids is not None:
                        lines = lines.filtered(lambda r: r.id in selected_ids)
                    html = getattr(self, table_method)(
                        lines, title, o2m_field, gf, fn,
                        selected_ids=selected_ids,
                    )
            except Exception as e:
                _logger.warning("_process_circular_content: error rendering %s: %s", field_name, e)
                html = ''

            for pattern in [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]:
                content = re.sub(pattern, html, content, flags=re.DOTALL)

        content = self._process_dynamic_placeholders(rec, content=content)
        return content