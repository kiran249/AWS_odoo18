from odoo import models, fields
import re
import logging

_logger = logging.getLogger(__name__)


class ProcurementPlanConsolidated(models.Model):
    _inherit = 'procurement.plan.consolidated'

    # ------------------------------------------------------------------
    # CRITICAL: Override general_content with sanitize=False
    #
    # If the base field on procurement.plan.consolidated is (or ever
    # becomes) declared as:
    #   general_content = fields.Html(string='Authorization Document')
    # it defaults to sanitize=True.
    #
    # Odoo's HTML sanitizer strips any tag not in its allowlist — including
    # <t t-out="object.field"> — so the dynamic placeholder tokens are
    # deleted by the ORM on every save, before they ever reach the database.
    #
    # Declaring the field again here with sanitize=False disables that
    # stripping so the tokens survive save → read → PDF rendering.
    # ------------------------------------------------------------------
    general_content = fields.Html(
        string='Authorization Document',
        sanitize=False,
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'procurement.plan.consolidated'

    # ------------------------------------------------------------------
    # Dynamic placeholder processing
    # ------------------------------------------------------------------

    def _process_dynamic_placeholders(self, record_object, content=None):
        """
        Process dynamic placeholders inside the HTML content and replace
        them with the actual field values from *record_object*.

        Supported placeholder syntaxes:
            <t t-out="object.field_name"></t>
            <t t-field="object.field_name"/>
            {{object.field_name}}

        Binary fields are replaced with an inline <img> tag.
        Many2one / recordset values use display_name.
        """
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

                # Binary field → inline image
                if field.type == 'binary' and last_record:
                    return (
                        f'<img src="/web/image/{last_record._name}'
                        f'/{last_record.id}/{field.name}"'
                        f' style="max-height:80px;"/>'
                    )

                # Relational field → display_name
                if hasattr(value, 'display_name'):
                    return value.display_name or ''

                # Many2many / One2many list
                if isinstance(value, (list, tuple)):
                    return ', '.join([
                        getattr(x, 'display_name', getattr(x, 'name', ''))
                        for x in value
                    ])

                return str(value if value is not None else '')

            except Exception as e:
                _logger.error("Error getting field value for %s: %s", field_path, e)
                return ''

        def replace_t_out(match):
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            return str(value)

        def replace_t_field(match):
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            return str(value)

        def replace_mustache(match):
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            return str(value)

        content = re.sub(
            r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>',
            replace_t_out,
            content,
            flags=re.DOTALL,
        )
        content = re.sub(
            r'<t\s+t-field="object\.([^"]+)"\s*/>',
            replace_t_field,
            content,
        )
        content = re.sub(
            r'\{\{\s*object\.([^}]+)\s*\}\}',
            replace_mustache,
            content,
        )

        return content

    # ------------------------------------------------------------------
    # Helper: safely resolve a Selection field's options into a dict,
    # whether the field's `selection` is a static list of tuples or a
    # callable (selection=lambda self: [...]) — as is the case here since
    # `state` is a related field whose target (procurement.plan.state)
    # defines its selection dynamically. fields_get() always returns the
    # resolved list regardless of which form was used.
    # ------------------------------------------------------------------

    def _get_selection_dict(self, record, field_name):
        field = record._fields.get(field_name)
        if not field or field.type != 'selection':
            return {}
        selection = record.fields_get([field_name]).get(field_name, {}).get('selection', [])
        return dict(selection)

    # ------------------------------------------------------------------
    # Helper: resolve segment1's real, user-facing label the same way
    # procurement.plan/.line do - via account.analytic.plan, not a
    # hardcoded string. ProcurementPlanConsolidated.get_views() does
    # arch.xpath("//field[@name='segment1']") on the FORM arch, which (via
    # //) also reaches the segment1 column nested inside the
    # consolidated_line_ids list, and overwrites its string with the
    # matching plan's name whenever one exists.
    # ------------------------------------------------------------------

    def _get_segment_label(self, field_name):
        plan = self.env['account.analytic.plan'].sudo().search(
            [('segments', '=', field_name)], limit=1
        )
        if plan:
            return plan.name
        field = self._fields.get(field_name)
        return field.string if field else field_name

    # ------------------------------------------------------------------
    # Helper: render procurement.plan.consolidated.lines records as an
    # HTML table, matching the REAL active list view (the "Consolidated
    # Lines" tab) and the actual data-population code (load_consolidated_
    # lines()), not just every field that technically exists on the model.
    #
    # load_consolidated_lines() only ever writes sequence, plan_id,
    # segment1, and estimated_amounts - fiscal_year_id/category/categ_id/
    # description are real fields on the model but are NEVER populated by
    # the current workflow (the older method that did set them,
    # action_generate_consolidated_lines, targets a different, unrelated
    # model - procurement.plan.consol.line - used by the now invisible="1"
    # "Plan Lines" tab). So those four are dropped here; Plan (plan_id),
    # which IS shown in the real list and IS populated, is added instead.
    #
    # Columns: Sequence | Plan | Organization(segment1) | Estimated Amount
    # | Status | Consolidated Item Line ID
    # ------------------------------------------------------------------

    def _get_consolidated_lines_table_html(self, records, title):
        if not records:
            return ''

        th = "border:1px solid #999; padding:5px 6px; background:#d9d9d9; font-weight:bold; font-size:9px; text-align:center;"
        td = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:right;"
        tdl = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:left;"

        def seg(rec, field):
            val = getattr(rec, field, False)
            return val.display_name if val else ''

        def fmt(val):
            try:
                return f"{float(val or 0):,.2f}"
            except Exception:
                return "0.00"

        f = records[0]._fields
        state_sel = self._get_selection_dict(records[0], 'state')
        segment1_label = self._get_segment_label('segment1')

        lbl_sequence = f['sequence'].string
        lbl_plan_id = f['plan_id'].string
        lbl_estimated_amounts = f['estimated_amounts'].string
        lbl_consolidated_line_id = f['consolidated_line_id'].string

        columns = [
            (lbl_sequence, 'sequence', False),
            (lbl_plan_id, 'plan_id', False),
            (segment1_label, 'segment1', False),
            (lbl_estimated_amounts, 'estimated_amounts', True),
            ('Status', 'state', False),
            (lbl_consolidated_line_id, 'consolidated_line_id', False),
        ]

        col_width = round(100.0 / len(columns), 2)
        header_html = ''.join(
            f'<th style="{th} width:{col_width}%;">{label}</th>' for label, _, _ in columns
        )

        html = f"""
        <div style="margin-top:14px; margin-bottom:6px;">
            <strong style="font-size:11px;">{title}</strong>
        </div>
        <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse; font-size:9px; table-layout:fixed;" border="1">
            <thead>
                <tr>
                    {header_html}
                </tr>
            </thead>
            <tbody>
        """

        total_amount = 0.0

        for rec in records:
            total_amount += rec.estimated_amounts or 0
            state_label = state_sel.get(rec.state, rec.state or '')

            def cell_value(field_name):
                if field_name == 'state':
                    return state_label
                if field_name == 'sequence':
                    return rec.sequence or ''
                if field_name == 'consolidated_line_id':
                    return rec.consolidated_line_id or ''
                if field_name == 'estimated_amounts':
                    return fmt(rec.estimated_amounts)
                return seg(rec, field_name)

            row_html = ''.join(
                f'<td style="{td if is_numeric else tdl}">{cell_value(field_name)}</td>'
                for _, field_name, is_numeric in columns
            )
            html += f"<tr>{row_html}</tr>"

        span_count = max(len(columns) - 3, 1)
        html += f"""
            <tr style="font-weight:bold; background:#f0f0f0;">
                <td style="{tdl}" colspan="{span_count}">TOTAL</td>
                <td style="{td}">{fmt(total_amount)}</td>
                <td style="{tdl}" colspan="2"></td>
            </tr>
        </tbody></table></div>
        """
        return html

    # ------------------------------------------------------------------
    # Helper: render procurement.plan.unit.status records as an HTML table.
    # Columns: Unit / Organization | Procurement Plan | Status
    # ------------------------------------------------------------------

    def _get_unit_status_table_html(self, records, title):
        if not records:
            return ''

        th = "border:1px solid #999; padding:5px 6px; background:#d9d9d9; font-weight:bold; font-size:9px; text-align:center;"
        tdl = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:left;"

        status_sel = self._get_selection_dict(records[0], 'status')

        html = f"""
        <div style="margin-top:14px; margin-bottom:6px;">
            <strong style="font-size:11px;">{title}</strong>
        </div>
        <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse; font-size:9px; table-layout:fixed;" border="1">
            <thead>
                <tr>
                    <th style="{th} width:45%;">Unit / Organization</th>
                    <th style="{th} width:35%;">Procurement Plan</th>
                    <th style="{th} width:20%;">Status</th>
                </tr>
            </thead>
            <tbody>
        """

        for rec in records:
            status_label = status_sel.get(rec.status, rec.status or '')
            plan_name = rec.plan_id.display_name if rec.plan_id else ''
            html += f"""
            <tr>
                <td style="{tdl}">{rec.unit_name or ''}</td>
                <td style="{tdl}">{plan_name}</td>
                <td style="{tdl}">{status_label}</td>
            </tr>
            """

        html += "</tbody></table></div>"
        return html

    # ------------------------------------------------------------------
    # Char placeholder fields — appear in dynamic placeholder picker
    # ------------------------------------------------------------------
    consolidated_line_content = fields.Char(string="Consolidated Lines")
    unit_status_content = fields.Char(string="Unit Submission Status")

    _TABLE_TO_SOURCE = {
        # Consolidated Lines tab shows procurement.plan.consolidated.lines records
        'consolidated_line_content': ('consolidated_line_ids', '_get_consolidated_lines_table_html', 'Consolidated Lines'),
        # Unit Submission Status tab shows procurement.plan.unit.status records
        'unit_status_content': ('unit_status_ids', '_get_unit_status_table_html', 'Unit Submission Status'),
    }

    def _get_procurement_plan_consolidated_children(self, rec, o2m_field):
        """
        Fetch child records for a placeholder table with explicit ORM
        search, bypassing any UI-only domain restriction on the one2many
        field itself (same reasoning as procurement.plan._get_procurement_
        plan_lines).
        """
        DOMAIN_MAP = {
            'consolidated_line_ids': [('procurement_plan_consolidated_id', '=', rec.id)],
            'unit_status_ids': [('consolidated_id', '=', rec.id)],
        }
        MODEL_MAP = {
            'consolidated_line_ids': 'procurement.plan.consolidated.lines',
            'unit_status_ids': 'procurement.plan.unit.status',
        }
        domain = DOMAIN_MAP.get(o2m_field)
        model = MODEL_MAP.get(o2m_field)
        if not domain or not model:
            return self.env['procurement.plan.consolidated.lines'].browse()

        if o2m_field == 'consolidated_line_ids':
            try:
                result = self.env[model].sudo().search(domain, order='sequence')
            except Exception:
                # Fall back to Python sort if `sequence` isn't sortable in SQL.
                result = self.env[model].sudo().search(domain)
                result = result.sorted(key=lambda r: r.sequence or 0)
        else:
            # procurement.plan.unit.status has no sequence field at all.
            result = self.env[model].sudo().search(domain, order='id')

        _logger.info("_get_procurement_plan_consolidated_children: o2m_field=%s, domain=%s, found=%d records",
                      o2m_field, domain, len(result))
        return result

    def _process_consolidated_content(self):
        """
        Render the Procurement Plan Consolidated PDF body.
        - No hardcoded blocks.
        - consolidated_line_content / unit_status_content appear in the
          placeholder picker.
        - User inserts e.g. {{object.consolidated_line_content}} → renders
          the full Consolidated Lines table with all rows (matching the UI).
        - All other {{object.field}} placeholders are resolved normally.
        """
        self.ensure_one()
        rec = self.sudo()

        # No General Statement yet: print the selected (or first) PDF Template.
        content = rec.general_content or self._get_plan_template_body()

        for field_name, (o2m_field, table_method, title) in self._TABLE_TO_SOURCE.items():
            lines = self._get_procurement_plan_consolidated_children(rec, o2m_field)
            html = getattr(self, table_method)(lines, title) if lines else ''

            for pattern in [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]:
                content = re.sub(pattern, html, content, flags=re.DOTALL)

        # Line tables built in the editor and their totals.
        content = self._expand_print_line_rows(content)
        content = self._replace_print_sums(content)

        content = self._process_dynamic_placeholders(rec, content=content)
        return content