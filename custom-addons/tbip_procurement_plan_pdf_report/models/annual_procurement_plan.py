from odoo import models, fields, api
import re
import logging

_logger = logging.getLogger(__name__)


class ProcurementPlan(models.Model):
    _inherit = 'procurement.plan'

    # ------------------------------------------------------------------
    # CRITICAL: Override general_content with sanitize=False
    #
    # If the base field on procurement.plan is (or ever becomes) declared as:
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

    show_deselect_all = fields.Boolean(
        compute="_compute_show_deselect_all"
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'procurement.plan'

    # ------------------------------------------------------------------
    # Dynamic placeholder processing  (mirrors budget_circular pattern)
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
            _logger.info("Replacing t-out %s → %s", match.group(0), value)
            return str(value)

        def replace_t_field(match):
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.info("Replacing t-field %s → %s", match.group(0), value)
            return str(value)

        def replace_mustache(match):
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.info("Replacing mustache %s → %s", match.group(0), value)
            return str(value)

        # Pattern 1: <t t-out="object.field_name">…</t>  (any content between tags)
        content = re.sub(
            r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>',
            replace_t_out,
            content,
            flags=re.DOTALL,
        )
        # Pattern 2: <t t-field="object.field_name"/>  (self-closing)
        content = re.sub(
            r'<t\s+t-field="object\.([^"]+)"\s*/>',
            replace_t_field,
            content,
        )
        # Pattern 3: {{object.field_name}}
        content = re.sub(
            r'\{\{\s*object\.([^}]+)\s*\}\}',
            replace_mustache,
            content,
        )

        return content

    # ------------------------------------------------------------------
    # Helper: resolve a segment field's real, user-facing label.
    #
    # Confirmed directly from procurement.plan.get_views(): it walks every
    # <field name="segmentN"> node in the arch (regardless of whether that
    # node already has a hardcoded string= in the XML) and unconditionally
    # overwrites it with node.set("string", plan.name or field_name.
    # capitalize()), where plan = account.analytic.plan matching
    # ('segments', '=', field_name). So any string= written directly in
    # the arch is only ever a fallback that's overwritten whenever a
    # matching plan exists - there is no genuinely "fixed" segment label.
    # We replicate that exact lookup here so the PDF matches the UI.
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
    # Helper: render procurement.plan.line records as an HTML table
    # Matches exactly what the "Plan Lines" list view shows, in the same
    # order as the arch:
    # Sequence | Source Project | Organization(seg1) | Project(seg6) |
    # Source of Fund(seg5) | Program(seg3) | Geo-Location(seg4) | seg2 |
    # Category | Sub-Category | Budget Code | Description | Est. Amount |
    # Available Budget | PO Amount | Remaining Balance | seg7..seg10 |
    # Approved Amount | Procurement Line ID
    #
    # IMPORTANT: procurement.plan.get_views() (the actual base module code)
    # overwrites EVERY segment field's `string` attribute at runtime via an
    # account.analytic.plan lookup - including segment1/3/4/5/6, which also
    # happen to have a hardcoded string= in the raw arch (e.g. "Project" for
    # segment6). That hardcoded text is only ever a fallback; get_views()
    # always replaces it with the matching plan's real name whenever one
    # exists. So there is NO genuinely "fixed" segment - all ten are
    # resolved the same dynamic way, via _get_segment_label() below. The
    # order here matches the arch's display order (segment1, segment6,
    # segment5, segment3, segment4, segment2, then segment7-10).
    # ------------------------------------------------------------------

    SEGMENT_DISPLAY_ORDER = [
        'segment1', 'segment6', 'segment5', 'segment3', 'segment4',
        'segment2', 'segment7', 'segment8', 'segment9', 'segment10',
    ]

    def _get_plan_lines_table_html(self, lines, title):
        if not lines:
            return ''

        th = "border:1px solid #999; padding:5px 6px; background:#d9d9d9; font-weight:bold; font-size:9px; text-align:center;"
        td = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:right;"
        tdl = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:left;"

        def seg(line, field):
            val = getattr(line, field, False)
            return val.display_name if val else ''

        def fmt(val):
            try:
                return f"{float(val or 0):,.2f}"
            except Exception:
                return "0.00"

        f = lines[0]._fields
        category_sel = dict(f['category'].selection)
        show_approved = any(line.plan_id.budget_approved for line in lines)
        show_available_budget = any(getattr(line.plan_id, 'fy_budget_approved', False) for line in lines)

        # Only show segment columns that actually have a value on at least
        # one line, so empty/unused ones don't clutter the PDF.
        used_segments = [
            s for s in self.SEGMENT_DISPLAY_ORDER
            if any(getattr(line, s, False) for line in lines)
        ]
        segment_labels = {s: self._get_segment_label(s) for s in used_segments}

        lbl_sequence = f['sequence'].string
        lbl_project_ref_id = f['project_ref_id'].string if 'project_ref_id' in f else 'Source Project'
        lbl_category = f['category'].string
        lbl_categ_id = f['categ_id'].string
        lbl_budget_code_id = f['budget_code_id'].string
        lbl_description = f['description'].string
        lbl_estimated_amounts = f['estimated_amounts'].string
        lbl_available_budget_amount = f['available_budget_amount'].string if 'available_budget_amount' in f else 'Available Budget'
        lbl_po_amount = f['po_amount'].string if 'po_amount' in f else 'PO Amount'
        lbl_remaining_balance = f['remaining_balance'].string if 'remaining_balance' in f else 'Remaining Balance'
        lbl_approved_budget_amount = f['approved_budget_amount'].string
        lbl_procurement_plan_item_id = f['procurement_plan_item_id'].string

        # Build the column list dynamically (label, td_field, is_numeric)
        # instead of hand-picking a width per column. Every column then
        # gets an equal share of 100%, so the row always sums correctly
        # and no column is ever left with a near-zero/undefined width -
        # which is what caused a header to wrap one letter per line.
        columns = [
            (lbl_sequence, 'sequence', False),
            (lbl_project_ref_id, 'project_ref_id', False),
        ]
        for s in used_segments:
            columns.append((segment_labels[s], s, False))
        columns += [
            (lbl_category, 'category', False),
            (lbl_categ_id, 'categ_id', False),
            (lbl_budget_code_id, 'budget_code_id', False),
            (lbl_description, 'description', False),
            (lbl_estimated_amounts, 'estimated_amounts', True),
        ]
        if show_available_budget:
            columns.append((lbl_available_budget_amount, 'available_budget_amount', True))
        columns += [
            (lbl_po_amount, 'po_amount', True),
            (lbl_remaining_balance, 'remaining_balance', True),
        ]
        if show_approved:
            columns.append((lbl_approved_budget_amount, 'approved_budget_amount', True))
            columns.append((lbl_procurement_plan_item_id, 'procurement_plan_item_id', False))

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

        totals = {'estimated_amounts': 0.0, 'available_budget_amount': 0.0,
                  'po_amount': 0.0, 'remaining_balance': 0.0, 'approved_budget_amount': 0.0}

        for line in lines:
            totals['estimated_amounts'] += line.estimated_amounts or 0
            totals['available_budget_amount'] += getattr(line, 'available_budget_amount', 0) or 0
            totals['po_amount'] += getattr(line, 'po_amount', 0) or 0
            totals['remaining_balance'] += getattr(line, 'remaining_balance', 0) or 0
            totals['approved_budget_amount'] += line.approved_budget_amount or 0

            cat = category_sel.get(line.category, line.category or '')

            def cell_value(field_name):
                if field_name == 'category':
                    return cat
                if field_name == 'description':
                    return line.description or ''
                if field_name == 'procurement_plan_item_id':
                    return line.procurement_plan_item_id or ''
                if field_name in ('sequence',):
                    return line.sequence or ''
                if field_name in ('estimated_amounts', 'available_budget_amount', 'po_amount', 'remaining_balance', 'approved_budget_amount'):
                    return fmt(getattr(line, field_name, 0))
                return seg(line, field_name)

            row_html = ''.join(
                f'<td style="{td if is_numeric else tdl}">{cell_value(field_name)}</td>'
                for _, field_name, is_numeric in columns
            )
            html += f"<tr>{row_html}</tr>"

        # TOTAL row: the trailing columns in the list are always the
        # amount columns (numeric) plus, only when show_approved, the
        # non-numeric Procurement Line ID column right after them. Every
        # other (leading) column gets spanned under a single "TOTAL" cell.
        trailing_count = len([c for c in columns if c[2]]) + (1 if show_approved else 0)
        span_count = max(len(columns) - trailing_count, 1)
        trailing_columns = columns[len(columns) - trailing_count:] if trailing_count else []

        total_cells = f'<td style="{tdl}" colspan="{span_count}">TOTAL</td>'
        for _, field_name, is_numeric in trailing_columns:
            if is_numeric:
                total_cells += f'<td style="{td}">{fmt(totals[field_name])}</td>'
            else:
                total_cells += f'<td style="{tdl}"></td>'

        html += f"""
            <tr style="font-weight:bold; background:#f0f0f0;">
                {total_cells}
            </tr>
        </tbody></table></div>
        """
        return html

    # ------------------------------------------------------------------
    # Char placeholder field — appears in dynamic placeholder picker
    # ------------------------------------------------------------------
    procurement_plan_line_content = fields.Char(string="Plan Lines")

    _TABLE_TO_SOURCE = {
        # "Plan Lines" tab shows procurement.plan.line records
        'procurement_plan_line_content': ('line_ids', '_get_plan_lines_table_html', 'Plan Lines'),
    }

    def _get_procurement_plan_lines(self, rec, o2m_field):
        """
        Fetch lines for a placeholder table with explicit ORM search.

        fields.One2many domain= is UI-only in Odoo 18 — Python access ignores it.
        We search procurement.plan.line directly by plan_id instead of
        relying on rec[o2m_field], for consistency and to allow future
        splitting (e.g. by category) the same way budget.circular splits
        revenue vs expenditure.
        """
        DOMAIN_MAP = {
            'line_ids': [('plan_id', '=', rec.id)],
        }
        MODEL_MAP = {
            'line_ids': 'procurement.plan.line',
        }
        domain = DOMAIN_MAP.get(o2m_field)
        model = MODEL_MAP.get(o2m_field)
        if not domain or not model:
            return self.env['procurement.plan.line'].browse()

        result = self.env[model].sudo().search(domain, order='sequence, sno')

        _logger.info("_get_procurement_plan_lines: o2m_field=%s, domain=%s, found=%d records",
                      o2m_field, domain, len(result))
        return result

    def _process_plan_content(self):
        """
        Render the Procurement Plan Authorization Document PDF body.
        - No hardcoded blocks.
        - procurement_plan_line_content appears in the placeholder picker.
        - User inserts e.g. {{object.procurement_plan_line_content}} →
          renders the full Plan Lines table with all rows (matching the UI).
        - All other {{object.field}} placeholders are resolved normally.
        """
        self.ensure_one()
        rec = self.sudo()

        # No General Statement yet: print the selected (or first) PDF Template.
        content = rec.general_content or self._get_plan_template_body()

        for field_name, (o2m_field, table_method, title) in self._TABLE_TO_SOURCE.items():
            # Explicit domain search — bypasses UI-only One2many domain filter
            lines = self._get_procurement_plan_lines(rec, o2m_field)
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

        # ------------------------------------------------------------
        # Append each selected line's own composed document (its
        # "Print Details" general_content, which already includes that
        # line's Est. L2 / Approved L2 tables via procurement.plan.line's
        # own _process_line_content) to the end of this plan's report.
        # ------------------------------------------------------------
        selected_lines = rec.line_ids.filtered(lambda l: l.include_in_plan_report)
        for line in selected_lines:
            line_content = line._process_line_content()
            if line_content:
                content += f"""
                <div style="page-break-before: always; margin-top:20px;">
                    <h3 style="font-size:12px; border-bottom:1px solid #999; padding-bottom:4px;">
                        Plan Line: {line.procurement_plan_item_id or line.sequence or ''}
                    </h3>
                    {line_content}
                </div>
                """

        return content

    # ------------------------------------------------------------------
    # "Select All" / "Deselect All" button on the Plan Lines tab. Toggles
    # include_in_plan_report on every line of this plan in one click.
    # show_deselect_all drives which of the two buttons is visible in the
    # view: True once every line is already checked (so the button flips
    # to "Deselect All"), False otherwise (button shows "Select All").
    # ------------------------------------------------------------------
    @api.depends('line_ids.include_in_plan_report')
    def _compute_show_deselect_all(self):
        for rec in self:
            rec.show_deselect_all = bool(rec.line_ids) and all(
                rec.line_ids.mapped('include_in_plan_report')
            )

    def action_select_all_lines(self):
        for rec in self:
            all_selected = all(rec.line_ids.mapped('include_in_plan_report'))
            rec.line_ids.write({
                'include_in_plan_report': not all_selected
            })