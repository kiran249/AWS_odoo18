from odoo import models, fields, api, _
import re
import logging

_logger = logging.getLogger(__name__)


class MonthlyConsolidatedCashPlan(models.Model):
    _inherit = 'monthly.consolidated.cash.plan'

    cash_plan_content = fields.Html(
        string='Report Content',
        sanitize=False,
        sanitize_tags=False,
        sanitize_attributes=False,
        sanitize_style=False,
        translate=True,
        help='Author the PDF layout here using placeholders like '
             '{{object.field_name}}, <t t-out="object.field_name"></t>, '
             'or <t t-field="object.field_name"/>. '
             'Use {{object.monthly_consolidated_cash_plan_content}} for the Consolidated Lines table.'
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    monthly_consolidated_cash_plan_content = fields.Char(string="Consolidated Cash Plan Content")

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'monthly.consolidated.cash.plan'

    def _get_report_title(self):
        self.ensure_one()
        if self.is_national:
            if self.plan_type == 'revenue':
                return _('National Monthly Consolidated Revenue')
            return _('National Monthly Consolidated Expenditure')
        else:
            if self.plan_type == 'revenue':
                return _('Monthly Consolidated Revenue')
            return _('Monthly Consolidated Expenditure')

    # ─────────────────────────────────────────────
    # Generic dynamic placeholder processor
    # ─────────────────────────────────────────────
    def _process_dynamic_placeholders(self, record_object, content=None):
        if not self.cash_plan_content and not content:
            return ''
        content = content or self.cash_plan_content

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
                    return f'''
                        <img src="/web/image/{last_record._name}/{last_record.id}/{field.name}"
                            style="max-height:80px;"/>
                    '''

                # ── NEW: resolve Selection fields to their label, not raw key ──
                if field.type == 'selection' and last_record:
                    if not value:
                        return ''
                    selection = last_record.fields_get([field.name])[field.name].get('selection', [])
                    return dict(selection).get(value, value)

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

    # ─────────────────────────────────────────────
    # Segment visibility — same logic as get_views
    # ─────────────────────────────────────────────
    def _get_visible_segment_columns(self):
        self.ensure_one()
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        columns = []

        for i in range(1, 11):
            field_name = f'segment{i}'
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1
            )
            if not plan or plan not in company_allowed_plans:
                continue
            columns.append({
                'field_name': field_name,
                'label': plan.name or field_name.capitalize(),
            })

        return columns

    # ─────────────────────────────────────────────
    # Consolidated Lines table
    # ─────────────────────────────────────────────
    def _get_cash_plan_lines_html(self):
        self.ensure_one()

        records = self.line_ids.sorted(key=lambda r: (r.sequence, r.id))

        if not records:
            return "<p>No Consolidated Lines</p>"

        segment_columns = self._get_visible_segment_columns()

        def fmt(val):
            try:
                return f"{val:,.2f}" if val else "0.00"
            except Exception:
                return "0.00"

        def get_display(rec_field):
            return rec_field.sudo().display_name if rec_field else ''

        # ── Header ──
        html = """
        <div style="margin-top:10px; margin-bottom:10px; font-size:10px;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
                <thead style="background:#f0f0f0;">
                    <tr>
        """
        for col in segment_columns:
            html += f'<th style="padding:4px; text-align:left;">{col["label"]}</th>'
        html += '<th style="padding:4px; text-align:left;">Account</th>'
        html += '<th style="padding:4px; text-align:right;">Approved Budget</th>'
        html += '<th style="padding:4px; text-align:right;">Planned Amount</th>'
        html += """
                    </tr>
                </thead>
                <tbody>
        """

        # ── Body ──
        for rec in records:
            html += "<tr>"
            for col in segment_columns:
                seg_value = getattr(rec, col['field_name'], False)
                html += f'<td style="padding:4px;">{get_display(seg_value)}</td>'

            html += f'<td style="padding:4px;">{get_display(rec.account_id)}</td>'
            html += f'<td style="text-align:right; padding:4px;">{fmt(rec.approved_budget)}</td>'
            html += f'<td style="text-align:right; padding:4px;">{fmt(rec.planned_amount)}</td>'
            html += "</tr>"

        # ── Totals row ──
        html += '<tr style="font-weight:bold; background:#f7f7f7;">'
        html += f'<td colspan="{len(segment_columns) + 1}" style="padding:4px; text-align:right;">Total</td>'
        html += f'<td style="text-align:right; padding:4px;">{fmt(sum(records.mapped("approved_budget")))}</td>'
        html += f'<td style="text-align:right; padding:4px;">{fmt(sum(records.mapped("planned_amount")))}</td>'
        html += "</tr>"

        html += """
                </tbody>
            </table>
        </div>
        """

        return html

    # ─────────────────────────────────────────────
    # Orchestrator
    # ─────────────────────────────────────────────
    def _process_cash_plan_report_content(self):
        self.ensure_one()

        content = self.cash_plan_content or ""

        lines_html = self._get_cash_plan_lines_html()

        content = re.sub(
            r'\{\{\s*object\.monthly_consolidated_cash_plan_content\s*\}\}',
            lines_html,
            content
        )
        content = re.sub(
            r'<t[^>]*t-out="object\.monthly_consolidated_cash_plan_content"[^>]*>.*?</t>',
            lines_html,
            content,
            flags=re.DOTALL
        )
        content = re.sub(
            r'<t[^>]*t-out="object\.monthly_consolidated_cash_plan_content"[^>]*/>',
            lines_html,
            content
        )

        content = self._process_dynamic_placeholders(self, content=content)

        return content