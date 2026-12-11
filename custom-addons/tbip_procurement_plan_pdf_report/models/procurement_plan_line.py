from odoo import models, fields
import re
import logging

_logger = logging.getLogger(__name__)


class ProcurementPlanLine(models.Model):
    _inherit = 'procurement.plan.line'

    # ------------------------------------------------------------------
    # CRITICAL: Override general_content with sanitize=False
    #
    # If the base field on procurement.plan.line is (or ever becomes)
    # declared as:
    #   general_content = fields.Html(string='Print Details')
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
        string='Print Details',
        sanitize=False,
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'procurement.plan.line'

    # ------------------------------------------------------------------
    # Checkbox shown as a column on the "Plan Lines" one2many list (inside
    # the procurement.plan form). When checked, this line's own composed
    # document (general_content above, including its Est. L2 / Approved L2
    # tables) is appended to the parent procurement.plan's PDF report.
    # ------------------------------------------------------------------
    include_in_plan_report = fields.Boolean(
        string="Include in Print",
        default=False,
        help="If checked, this line's own Print Details document is "
             "appended to the Procurement Plan's Authorization Document "
             "PDF when it is printed.",
    )

    # ------------------------------------------------------------------
    # Dynamic placeholder processing  (same pattern as procurement.plan)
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
    # Helper: render product_detail_ids / product_approved_ids records as
    # an HTML table.
    #
    # The two one2manys are NOT identical: product_detail_ids (Est. L2
    # Details) additionally has budget_code_id, date_from, date_to, lots,
    # and est_unit_price, which product_approved_ids (Approved L2 Details)
    # does not. Rather than hardcoding two separate methods, this one
    # checks which optional fields actually exist on the given records'
    # model and only includes those columns when present - so it stays
    # correct for both one2manys without duplicating the whole method.
    #
    # Segment column labels are pulled via account.analytic.plan at render
    # time (see _get_segment_label below) instead of being hardcoded, so
    # if segment labels are customised elsewhere (e.g. to "Organization",
    # "Source of Fund", "Geo-Location", "Project" as shown in the
    # screenshot) the report automatically matches whatever the UI
    # currently shows. None of the segments on this arch have a hardcoded
    # string= override (unlike procurement.plan's Plan Lines list), so
    # all 10 stay fully dynamic here.
    # ------------------------------------------------------------------

    SEGMENT_FIELDS = ['segment1', 'segment2', 'segment3', 'segment4', 'segment5',
                      'segment6', 'segment7', 'segment8', 'segment9', 'segment10']

    # Optional columns that only exist on product_detail_ids' model
    # (procurement.plan.product.detail), not on product_approved_ids'
    # model (procurement.plan.product.approved).
    OPTIONAL_DETAIL_FIELDS = ['budget_code_id', 'date_from', 'date_to', 'lots', 'est_unit_price']

    # ------------------------------------------------------------------
    # Helper: resolve a segment field's real, user-facing label.
    #
    # segment1..segment10 are declared in Python with a static fallback
    # string ("Segment 1", "Segment 2", ...), but the actual UI relabels
    # them at runtime based on account.analytic.plan (see e.g.
    # procurement.plan.consolidated.get_views(), which does exactly this
    # lookup and sets node.set("string", plan.name) on the view arch).
    # We replicate that same lookup here so the PDF matches the UI.
    # ------------------------------------------------------------------

    def _get_segment_label(self, field_name):
        plan = self.env['account.analytic.plan'].sudo().search(
            [('segments', '=', field_name)], limit=1
        )
        if plan:
            return plan.name
        field = self._fields.get(field_name)
        return field.string if field else field_name

    def _get_product_detail_table_html(self, records, title):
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

        def fmt_date(val):
            return val.strftime('%d-%m-%Y') if val else ''

        rec_fields = records[0]._fields

        # Only show segment columns that actually have a value on at least
        # one record, so empty/unused segments don't clutter the PDF.
        used_segments = [
            f for f in self.SEGMENT_FIELDS
            if any(getattr(r, f, False) for r in records)
        ]
        segment_labels = {f: self._get_segment_label(f) for f in used_segments}

        # Only include the detail-only fields that actually exist on this
        # model (product_approved_ids' model won't have them at all).
        available_optional_fields = [f for f in self.OPTIONAL_DETAIL_FIELDS if f in rec_fields]

        lbl_sequence = rec_fields['sequence'].string
        lbl_product_id = rec_fields['product_id'].string
        lbl_procurement_method = rec_fields['procurement_method'].string
        lbl_objective = rec_fields['objective'].string
        lbl_estimated_amounts = rec_fields['estimated_amounts'].string

        # Build the column list dynamically instead of hand-picking a
        # width per column, so every column gets an equal, guaranteed-
        # to-sum-to-100% share regardless of which optional/segment
        # columns are present for this particular one2many.
        columns = [
            (lbl_sequence, 'sequence', False),
            (lbl_product_id, 'product_id', False),
            (lbl_procurement_method, 'procurement_method', False),
            (lbl_objective, 'objective', False),
        ]
        for s in used_segments:
            columns.append((segment_labels[s], s, False))
        for opt in available_optional_fields:
            is_numeric = opt == 'est_unit_price'
            columns.append((rec_fields[opt].string, opt, is_numeric))
        columns.append((lbl_estimated_amounts, 'estimated_amounts', True))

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

            def cell_value(field_name):
                if field_name == 'procurement_method':
                    return rec.procurement_method.name or ''
                if field_name == 'objective':
                    return rec.objective or ''
                if field_name == 'sequence':
                    return rec.sequence or ''
                if field_name in ('date_from', 'date_to'):
                    return fmt_date(getattr(rec, field_name, False))
                if field_name == 'lots':
                    return getattr(rec, 'lots', '') or ''
                if field_name in ('estimated_amounts', 'est_unit_price'):
                    return fmt(getattr(rec, field_name, 0))
                return seg(rec, field_name)

            row_html = ''.join(
                f'<td style="{td if is_numeric else tdl}">{cell_value(field_name)}</td>'
                for _, field_name, is_numeric in columns
            )
            html += f"<tr>{row_html}</tr>"

        span_count = max(len(columns) - 1, 1)
        html += f"""
            <tr style="font-weight:bold; background:#f0f0f0;">
                <td style="{tdl}" colspan="{span_count}">TOTAL</td>
                <td style="{td}">{fmt(total_amount)}</td>
            </tr>
        </tbody></table></div>
        """
        return html

    # ------------------------------------------------------------------
    # Char placeholder fields — appear in dynamic placeholder picker
    # ------------------------------------------------------------------
    product_detail_content = fields.Char(string="Est. L2 Details")
    product_approved_content = fields.Char(string="Approved L2 Details")

    _TABLE_TO_SOURCE = {
        # "Est. L2 Details" tab shows product_detail_ids records
        'product_detail_content': ('product_detail_ids', '_get_product_detail_table_html', 'Est. L2 Details'),
        # "Approved L2 Details" tab shows product_approved_ids records
        'product_approved_content': ('product_approved_ids', '_get_product_detail_table_html', 'Approved L2 Details'),
    }

    def _get_procurement_plan_line_children(self, rec, o2m_field):
        """
        Fetch child records for a placeholder table with explicit ORM
        search, bypassing any UI-only domain restriction on the one2many
        field itself (same reasoning as procurement.plan._get_procurement_
        plan_lines).
        """
        DOMAIN_MAP = {
            'product_detail_ids': [('line_id', '=', rec.id)],
            'product_approved_ids': [('plan_line_id', '=', rec.id)],
        }
        MODEL_MAP = {
            'product_detail_ids': 'procurement.plan.product.detail',
            'product_approved_ids': 'procurement.plan.product.approved',
        }
        domain = DOMAIN_MAP.get(o2m_field)
        model = MODEL_MAP.get(o2m_field)
        if not domain or not model:
            return self.env['procurement.plan.product.detail'].browse()

        try:
            result = self.env[model].sudo().search(domain, order='sequence')
        except Exception:
            # Fall back to Python sort if `sequence` isn't a stored/sortable
            # field on this model (same issue seen with auth.document.record).
            result = self.env[model].sudo().search(domain)
            result = result.sorted(key=lambda r: r.sequence or 0)

        _logger.info("_get_procurement_plan_line_children: o2m_field=%s, domain=%s, found=%d records",
                      o2m_field, domain, len(result))
        return result

    def _process_line_content(self):
        """
        Render the Procurement Plan Line "Print Details" PDF body.
        - No hardcoded blocks.
        - product_detail_content / product_approved_content appear in the
          placeholder picker.
        - User inserts e.g. {{object.product_detail_content}} → renders the
          full Est. L2 Details table with all rows (matching the UI).
        - All other {{object.field}} placeholders are resolved normally.
        """
        self.ensure_one()
        rec = self.sudo()

        content = rec.general_content or ''

        for field_name, (o2m_field, table_method, title) in self._TABLE_TO_SOURCE.items():
            lines = self._get_procurement_plan_line_children(rec, o2m_field)
            html = getattr(self, table_method)(lines, title) if lines else ''

            for pattern in [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]:
                content = re.sub(pattern, html, content, flags=re.DOTALL)

        content = self._process_dynamic_placeholders(rec, content=content)
        return content