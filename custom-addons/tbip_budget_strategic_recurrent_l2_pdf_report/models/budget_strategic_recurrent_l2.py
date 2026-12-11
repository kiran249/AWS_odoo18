import logging
import re
from collections import OrderedDict
import base64
from odoo import _, api, fields, models
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval, time as safe_time
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
from odoo.exceptions import UserError
from odoo.tools.image import image_data_uri



_logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Monetary display format (K / M / B).
# Mirrors FORMAT_DIVISORS in tbip_monetary_formatter (monetary_field_patch.js)
# and MATRIX_FORMAT_DIVISORS in tbip_budget_plan_pdf_report.
# The selected format arrives in the report context (`monetary_format`) from
# recurrent_l2_print_current_view.js, with the hidden `monetary_format` field
# on budget.strategic.recurrent.l2 as fallback (e.g. PDFs rendered server-side
# by action_notify_hods). No K/M/B suffix is rendered on values; the scale is
# stated once via _get_monetary_format_note().
# ---------------------------------------------------------------------------

MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1},
    'k': {'divisor': 1000},
    'm': {'divisor': 1000000},
    'b': {'divisor': 1000000000},
}


# ---------------------------------------------------------------------------
# Print? flag on L2 line  (unchanged)
# ---------------------------------------------------------------------------

class BudgetStrategicRecurrentL2Line(models.Model):
    _inherit = 'budget.strategic.recurrent.l2.line'

    include_in_l2_report = fields.Boolean(
        string="Print?",
        default=False,
    )


# ---------------------------------------------------------------------------
# PDF rendering mixin on L2 header
# ---------------------------------------------------------------------------

class BudgetStrategicRecurrentL2(models.Model):
    _name = 'budget.strategic.recurrent.l2'
    _inherit = ['budget.strategic.recurrent.l2', 'pdf.template.mixin']

    general_instructions = fields.Html(
        string='General Instructions',
        sanitize=False,
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    pdf_template_id = fields.Many2one(
        'pdf.template',
        string='PDF Template',
        domain="[('model_id.model', '=', model_name)]",
    )

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # recurrent_l2_print_current_view.js and used by the PDF report.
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
            rec.model_name = 'budget.strategic.recurrent.l2'

    # -----------------------------------------------------------------------
    # Placeholder Char fields — appear in the dynamic placeholder picker
    # Mirrors the annex_*_content pattern from budget.circular
    # -----------------------------------------------------------------------

    current_content = fields.Char(string="Current Content")
    l2_lines_plus1_content   = fields.Char(string="L2 Lines (Plus 1)")
    l2_lines_plus2_content   = fields.Char(string="L2 Lines (Plus 2)")

    # Maps placeholder field name → (o2m_field, year_label)
    _L2_ANNEX_TO_SOURCE = {
        'current_content': ('l2_line_ids',       'Current'),
        'l2_lines_plus1_content':   ('l2_line_plus1_ids', 'Plus 1'),
        'l2_lines_plus2_content':   ('l2_line_plus2_ids', 'Plus 2'),
    }
    
    def action_notify_hods(self):
        self.ensure_one()

        year_focus = self.env.context.get('year_focus', 'current')
        year_map = {
            'current': ('l2_line_ids',       'current_content',        'Current'),
            'plus1':   ('l2_line_plus1_ids', 'l2_lines_plus1_content', 'Plus 1'),
            'plus2':   ('l2_line_plus2_ids', 'l2_lines_plus2_content', 'Plus 2'),
        }
        o2m_field, placeholder_field, year_label = year_map.get(
            year_focus, year_map['current'])

        target_lines = self[o2m_field]

        hod_to_orgs = {}
        for line in target_lines:
            org = line.segment1
            print(f"[notify_hods] line={line.id} segment1={org.display_name if org else None} "
                f"hod_id={org.hod_id if org else None} "
                f"hod_type={type(org.hod_id).__name__ if org and org.hod_id else None}")
            if not org:
                continue
            hod = getattr(org, 'hod_id', False)
            if not hod:
                continue
            hod_to_orgs.setdefault(hod, self.env['account.analytic.account'])
            hod_to_orgs[hod] |= org

        if not hod_to_orgs:
            raise UserError(_(
                "No HODs found on the organizations in the %s lines."
            ) % year_label)

        original_instructions = self.general_instructions
        placeholder_present = f'object.{placeholder_field}' in (original_instructions or '')
        temp_content_used = False
        if not placeholder_present:
            self.sudo().write({
                'general_instructions': f'<t t-out="object.{placeholder_field}"></t>',
            })
            temp_content_used = True

        try:
            report = self.env.ref(
                'tbip_budget_strategic_recurrent_l2_pdf_report.action_budget_strategic_recurrent_l2_pdf_report'
            )
            for hod, org_set in hod_to_orgs.items():
                report_ctx = report.with_context(filter_segment1_ids=tuple(org_set.ids))
                pdf_content, _ct = report_ctx._render_qweb_pdf(
                    report_ctx.report_name, self.ids)
                attachment = self.env['ir.attachment'].create({
                    'name': "Strategic Recurrent L2",
                    'type': 'binary',
                    'raw': pdf_content,
                    'res_model': self._name,
                    'res_id': self.id,
                    'mimetype': 'application/pdf',
                })
                print(f"[notify_hods] sending to hod={hod.login} "
                  f"partner_id={hod.partner_id.id} partner_name={hod.partner_id.name} "
                  f"attachment_id={attachment.id} attachment_name={attachment.name}")
                self.message_notify(
                    partner_ids=hod.partner_id.ids,
                    body=_(
                        "You have been notified regarding Strategic Recurrent L2 allocations. "
                        ),
                    subject=_("Strategic Recurrent L2 Notification - %s"),
                    attachment_ids=[attachment.id],
                )
        finally:
            if temp_content_used:
                self.sudo().write({'general_instructions': original_instructions})

        hod_names = ', '.join(hod.name for hod in hod_to_orgs)
        self.message_post(
            body=_("Notification sent to HOD(s): %s") % hod_names,
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Notification sent"),
                'message': _("Notified %s HOD(s) for %s.") % (len(hod_to_orgs), year_label),
                'type': 'success',
                'sticky': False,
            }
        }
    
    
    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.general_instructions = self._normalise_template_html(rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        if not html: return html
        import re
        html = re.sub(r'(?is)<!doctype[^>]*>', '', html)
        html = re.sub(r'(?is)</?html[^>]*>', '', html)
        html = re.sub(r'(?is)<head\b.*?</head>', '', html)
        html = re.sub(r'(?is)</?body[^>]*>', '', html)
        return html.strip()

    # -----------------------------------------------------------------------
    # Segment access restriction
    # -----------------------------------------------------------------------

    def _filter_allowed_segments(self, lines):
        """Same rule as the record rule on the L2 line model:
            ['|', ('segment1', '=', False),
                  ('segment1', 'child_of', user.allowed_segment1_ids.ids)]
            if user.allowed_segment1_ids else [(1, '=', 1)]
        Applied explicitly so the PDF never depends on sudo / cache state.
        """
        if not lines:
            return lines
        user = self.env.user
        allowed = getattr(user, 'allowed_segment1_ids',
                          self.env['account.analytic.account'])
        if not allowed:
            return lines
        allowed_ids = set(
            self.env['account.analytic.account'].sudo().search(
                [('id', 'child_of', allowed.ids)]).ids)
        kept = lines.sudo().filtered(
            lambda l: not l.segment1 or l.segment1.id in allowed_ids)
        _logger.debug(
            "L2 PDF segment filter: user=%s kept %s of %s lines",
            user.login, len(kept), len(lines))
        return lines.browse(kept.ids)

    # -----------------------------------------------------------------------
    # Three-state Print? filter
    # -----------------------------------------------------------------------

    PRINT_FLAG_FIELD = 'include_in_l2_report'

    def _filter_print_selected(self, records, group_fields=None):
        if not records:
            return records
        if self.PRINT_FLAG_FIELD not in records._fields:
            return records
        if group_fields:
            return records
        selected = records.filtered(lambda r: r[self.PRINT_FLAG_FIELD])
        if not selected or len(selected) == len(records):
            return records
        return selected

    def _get_print_selected_ids(self, records):
        """Return the set of ticked (Print?) record IDs for a partial selection.

        Three-state logic:
            - None ticked -> None  (print everything)
            - All ticked  -> None  (print everything)
            - Some ticked -> set() of ticked IDs (print only those)

        Used for flat AND grouped tables. For grouped tables the selection is
        applied inside _render_group_rows(), so Group By no longer ignores the
        Print? ticks.
        """
        if not records or self.PRINT_FLAG_FIELD not in records._fields:
            return None
        selected = records.filtered(lambda r: r[self.PRINT_FLAG_FIELD])
        if not selected or len(selected) == len(records):
            return None
        return set(selected.ids)

    # -----------------------------------------------------------------------
    # View-state helpers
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

    # -----------------------------------------------------------------------
    # Fold helpers  (unchanged)
    # -----------------------------------------------------------------------

    def _match_fold_node(self, sub_ids, nodes, label=None):
        if not nodes:
            return None
        best, best_overlap = None, 0
        for node in nodes:
            node_ids = set(node.get('ids') or [])
            overlap = len(node_ids & sub_ids)
            if overlap > best_overlap:
                best_overlap, best = overlap, node
        if best_overlap:
            return best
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
            node_label = str(node.get('label') or '').strip()
            if not node_label:
                continue
            for key, data in groups.items():
                if key in used_keys:
                    continue
                group_label = str(data.get('label') or '').strip()
                if group_label and (
                    group_label == node_label or
                    group_label.endswith(node_label) or
                    node_label.endswith(group_label) or
                    group_label in node_label or
                    node_label in group_label
                ):
                    ordered.append(data)
                    used_keys.add(key)
                    break
        for key, data in groups.items():
            if key not in used_keys:
                ordered.append(data)
        return ordered

    # -----------------------------------------------------------------------
    # Table styles  (unchanged)
    # -----------------------------------------------------------------------

    def _table_styles(self):
        th = (
            "border:1px solid #999; padding:2px 4px; background:#d9d9d9; "
            "font-weight:bold; font-size:8px; text-align:center; "
            "word-wrap:break-word; overflow-wrap:break-word; white-space:normal;"
        )
        td_r = (
            "border:1px solid #ccc; padding:2px 4px; font-size:9px; "
            "text-align:right; word-wrap:break-word; white-space:nowrap;"
        )
        td_l = (
            "border:1px solid #ccc; padding:2px 4px; font-size:9px; "
            "text-align:left; word-wrap:break-word;"
        )
        return th, td_r, td_l

    # -----------------------------------------------------------------------
    # Monetary display format (K / M / B)
    # -----------------------------------------------------------------------

    def action_sync_monetary_format(self, monetary_format):
        """
        Called from recurrent_l2_print_current_view.js (in the background)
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
        """Scale note shown above each L2 lines table. Empty for Default."""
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
        """All PDF amounts go through here (L2 line rows, TOTAL rows and the
        planned amounts in meta): selected K / M / B format."""
        try:
            return self._format_monetary_value(float(val or 0))
        except Exception:
            return "0.00"

    # -----------------------------------------------------------------------
    # Group renderer
    # -----------------------------------------------------------------------

    def _render_group_rows(self, recs, fields_list, row_fn, col_count, td_l, depth=0, nodes=None, td_r=None,
                           selected_ids=None, return_printed=False):
        """Recursively render grouped rows, respecting the UI fold state.

        Group header: label + count + subtotal (shown even when the group is
        folded, same as the list view's group row aggregate).

        Print? behaviour (selected_ids not None = partial selection):
            - expanded group : only ticked lines are printed; the header count
                               and subtotal follow what is printed beneath it;
                               a group with nothing ticked is skipped
            - collapsed group: header only, count and subtotal of all its lines
                               (same as what the user sees on screen)

        return_printed=True returns (html, printed_records) so the caller can
        build the TOTAL row from exactly what was printed.
        """

        def _level(recs, fields_list, depth, nodes):
            empty = recs[:0]

            # Leaf level: plain rows, filtered by the Print? selection.
            if not fields_list:
                if selected_ids is not None:
                    recs = recs.filtered(lambda r: r.id in selected_ids)
                return "".join(row_fn(r, depth) for r in recs), recs

            field = fields_list[0]
            field_obj = recs._fields.get(field)
            field_label = (
                field_obj._description_string(self.env) if field_obj else field
            )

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
                    groups[key] = {'label': label, 'ids': []}
                groups[key]['ids'].append(r.id)

            ordered_groups = self._order_groups_by_fold_nodes(groups, nodes)
            out = ""
            printed = empty

            for data in ordered_groups:
                ids = set(data['ids'])
                sub = recs.filtered(lambda r, ids=ids: r.id in ids)
                indent = depth * 15
                label_text = data['label']

                # Fold state decided BEFORE the header so the header count /
                # subtotal can follow the Print? selection.
                if not nodes:
                    expanded = True
                    child_nodes = None
                else:
                    matched = self._match_fold_node(ids, nodes, label=label_text)
                    if matched is not None:
                        expanded = bool(matched.get('expanded'))
                        child_nodes = matched.get('children')
                    else:
                        any_expanded = any(n.get('expanded') for n in nodes)
                        expanded = not any_expanded
                        child_nodes = None

                if expanded:
                    child_html, child_printed = _level(
                        sub, fields_list[1:], depth + 1, child_nodes)
                    if not child_printed:
                        # Nothing ticked inside this group -> skip it.
                        continue
                    total_src = child_printed
                else:
                    child_html = ""
                    total_src = sub

                # Group header: label + subtotal (shown even when folded)
                subtotal = sum(total_src.mapped('proposed_amount'))
                out += (
                    f'<tr style="background:#f7f7f7;">'
                    f'<td colspan="{col_count - 1}" '
                    f'style="{td_l} padding-left:{5 + indent}px; font-weight:bold;">'
                    f'{field_label} : {label_text} ({len(total_src)})'
                    f'</td>'
                    f'<td style="{td_r or td_l} font-weight:bold;">{self._fmt(subtotal)}</td>'
                    f'</tr>'
                )
                out += child_html
                printed |= total_src

            return out, printed

        html, printed = _level(recs, fields_list, depth, nodes)
        if return_printed:
            return html, printed
        return html

    # -----------------------------------------------------------------------
    # Core HTML table builder
    # -----------------------------------------------------------------------

    def _get_l2_lines_table_html(self, lines, year_label, o2m_field, group_fields=None, fold_nodes=None,
                                 selected_ids=None):
        if not lines:
            msg = self.env._("No lines for %s.") % year_label
            return (
                f'<p style="font-style:italic; color:#888; font-size:10px; margin:6px 0;">'
                f'{msg}</p>'
            )

        th, td_r, td_l = self._table_styles()
        col_count = 2

        html = f"""
        {self._get_monetary_format_note_html()}
        <table style="width:100%; border-collapse:collapse; font-size:9px;" border="1">
            <thead>
                <tr>
                    <th style="{th}; width:70%;">{self.env._('Organization')}</th>
                    <th style="{th}; width:30%;">{self.env._('Proposed Amount')}</th>
                </tr>
            </thead>
            <tbody>
        """

        def row_fn(line, depth=0):
            indent = depth * 15
            org = line.segment1.display_name if line.segment1 else ''
            amt = self._fmt(line.proposed_amount)
            return (
                f'<tr>'
                f'<td style="{td_l} padding-left:{5 + indent}px;">{org}</td>'
                f'<td style="{td_r}">{amt}</td>'
                f'</tr>'
            )

        if group_fields:
            body, printed = self._render_group_rows(
                lines, group_fields, row_fn, col_count, td_l, 0, fold_nodes, td_r,
                selected_ids=selected_ids, return_printed=True,
            )
            html += body
        else:
            # Flat table: lines are already Print?-filtered by the caller.
            printed = lines
            for line in lines:
                html += row_fn(line)

        # TOTAL follows exactly what is printed.
        total = sum(printed.mapped('proposed_amount'))

        html += f"""
            <tr style="font-weight:bold; background:#f0f0f0;">
                <td style="{td_l}">{self.env._('TOTAL')}</td>
                <td style="{td_r}">{self._fmt(total)}</td>
            </tr>
            </tbody>
        </table>
        """
        return html

    # -----------------------------------------------------------------------
    # Dynamic placeholder processor  (new — mirrors circular report)
    # -----------------------------------------------------------------------

    def _process_dynamic_placeholders(self, record_object, content=None):
        """Substitute {{ object.field }} / t-out / t-field tokens with live values."""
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
                # same K / M / B display format as the L2 line tables.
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

    # -----------------------------------------------------------------------
    # Main entry point called from QWeb template
    # -----------------------------------------------------------------------

    def _process_l2_report_content(self):
        """
        Returns a dict with keys: meta, current_html, plus1_html, plus2_html,
        and general_instructions_html (general_instructions with all placeholders
        substituted, including o2m table placeholders).
        """
        self.ensure_one()
        rec = self.sudo()

        # -- build each year tab's HTML and collect it --
        TAB_MAP = {
            'l2_line_ids':       ('current', 'Current'),
            'l2_line_plus1_ids': ('plus1',   'Plus 1'),
            'l2_line_plus2_ids': ('plus2',   'Plus 2'),
        }

        result = {}
        rendered_tabs = {}   # o2m_field → html, reused for placeholder substitution

        filter_segment1_ids = self.env.context.get('filter_segment1_ids')
        for o2m_field, (year_type, year_label) in TAB_MAP.items():
            lines = rec[o2m_field]
            if filter_segment1_ids and lines:
                lines = lines.filtered(lambda l: l.segment1.id in filter_segment1_ids)
            group_fields, fold_nodes = [], None
            if lines:
                lines, group_fields, fold_nodes = self._get_view_state(o2m_field, lines)

            # Print? ticks:
            #   - flat table   : drop unticked lines right here
            #   - grouped table: _render_group_rows drops them per expanded
            #                    group (collapsed groups print as on screen)
            selected_ids = self._get_print_selected_ids(lines)
            if not group_fields and selected_ids is not None:
                lines = lines.filtered(lambda r: r.id in selected_ids)

            html = self._get_l2_lines_table_html(
                lines, year_label, o2m_field, group_fields, fold_nodes,
                selected_ids=selected_ids,
            )
            result[year_type] = html
            rendered_tabs[o2m_field] = html

        # -- get the body to print from the shared mixin --
        # Prints the record's own edited general_instructions; falls back to the
        # template only when the record has no HTML. Single source of truth in
        # pdf.template.mixin, so all report modules behave identically.
        content = rec._get_pdf_print_body()

        for field_name, (o2m_field, year_label) in self._L2_ANNEX_TO_SOURCE.items():
            tab_html = rendered_tabs.get(o2m_field, '')
            for pattern in [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]:
                content = re.sub(pattern, tab_html, content, flags=re.DOTALL)

        # -- substitute remaining scalar field placeholders --
        content = self._process_dynamic_placeholders(rec, content=content)
        result['general_instructions_html'] = content

        # -- meta info --
        parent = rec.expenditure_line_id
        ceiling = parent.strategic_ceiling_expenditure_id if parent else False
        result['meta'] = {
            'ref':            rec.name or '',
            'ceiling_name':   ceiling.name if ceiling else '',
            'ceiling_type':   parent.budget_ceiling_type_id.name
                              if parent and parent.budget_ceiling_type_id else '',
            'planned':        self._fmt(rec.planned_amount),
            'planned_plus1':  self._fmt(rec.planned_amount_plus1),
            'planned_plus2':  self._fmt(rec.planned_amount_plus2),
            'company':        rec.company_id,
        }
        return result