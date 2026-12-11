from odoo import models, fields, api, _
import re
import logging

_logger = logging.getLogger(__name__)


class AnnualCashPlan(models.Model):
    _inherit = 'annual.cash.plan'

    cash_plan_content = fields.Html(
        string='Report Content', sanitize=False, translate=True,
        help='Author the PDF layout here using placeholders like '
             '{{object.field_name}}, <t t-out="object.field_name"></t>, '
             'or <t t-field="object.field_name"/>. '
             'Use {{object.cash_plan_lines_content}} for the Cash Plan Lines table.'
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    annual_cash_plan_content = fields.Char(string="Annual Cash Plan Content")

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'annual.cash.plan'

    
    def _get_report_title(self):
        self.ensure_one()
        if self.is_debt_plan:
            if self.plan_type == 'revenue':
                return _('Public Debt and Grant Annual Forecast')
            return _('Public Debt Cash Plan')
        else:
            if self.plan_type == 'revenue':
                return _('Annual Revenue Forecast')
            return _('Annual Expenditure Cash Plan')
    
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
            value = get_field_value(record_object, match.group(1).strip())
            return str(value)

        def replace_t_field(match):
            value = get_field_value(record_object, match.group(1).strip())
            return str(value)

        def replace_mustache(match):
            value = get_field_value(record_object, match.group(1).strip())
            return str(value)

        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', replace_t_out, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-field="object\.([^"]+)"\s*/>', replace_t_field, content)
        content = re.sub(r'\{\{\s*object\.([^}]+)\s*\}\}', replace_mustache, content)

        return content

    # ─────────────────────────────────────────────
    # Segment visibility — SAME logic as get_views,
    # so the PDF table always matches the UI.
    # ─────────────────────────────────────────────
    def _get_visible_segment_columns(self):
        """Return the list of visible segment columns (field_name + label),
        using the exact same allowed-plan check used in get_views()."""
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
    # Cash Plan Lines table (equivalent of
    # _get_planning_lines_html on budget.planning)
    # ─────────────────────────────────────────────
    def _get_cash_plan_lines_html(self):
        self.ensure_one()

        records = self.line_ids.sorted(key=lambda r: (r.sequence, r.id))

        if not records:
            return "<p>No Cash Plan Lines</p>"

        segment_columns = self._get_visible_segment_columns()

        def fmt(val):
            try:
                return f"{val:,.2f}" if val else "0.00"
            except Exception:
                return "0.00"

        def get_display(rec_field):
            return rec_field.sudo().display_name if rec_field else ''

        first = records[0]
        month_labels = []
        for idx in range(1, 13):
            label = getattr(first, f'month_label_{idx:02d}', False)
            month_labels.append(label or f"Month {idx}")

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
        for label in month_labels:
            html += f'<th style="padding:4px; text-align:right; white-space:normal;">{label}</th>'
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

            for idx in range(1, 13):
                amount = getattr(rec, f'month_{idx:02d}', 0.0)
                html += f'<td style="text-align:right; padding:4px;">{fmt(amount)}</td>'

            html += "</tr>"

        # ── Totals row ──
        html += '<tr style="font-weight:bold; background:#f7f7f7;">'
        html += f'<td colspan="{len(segment_columns) + 1}" style="padding:4px; text-align:right;">Total</td>'
        html += f'<td style="text-align:right; padding:4px;">{fmt(sum(records.mapped("approved_budget")))}</td>'
        for idx in range(1, 13):
            total = sum(records.mapped(f'month_{idx:02d}'))
            html += f'<td style="text-align:right; padding:4px;">{fmt(total)}</td>'
        html += "</tr>"

        html += """
                </tbody>
            </table>
        </div>
        """

        return html

    # ─────────────────────────────────────────────
    # Orchestrator (equivalent of _process_budget_content)
    # ─────────────────────────────────────────────
    def _process_cash_plan_report_content(self):
        self.ensure_one()

        content = self.cash_plan_content or ""

        lines_html = self._get_cash_plan_lines_html()

        content = re.sub(
            r'\{\{\s*object\.annual_cash_plan_content\s*\}\}',
            lines_html,
            content
        )
        content = re.sub(
            r'<t[^>]*t-out="object\.annual_cash_plan_content"[^>]*>.*?</t>',
            lines_html,
            content,
            flags=re.DOTALL
        )
        content = re.sub(
            r'<t[^>]*t-out="object\.annual_cash_plan_content"[^>]*/>',
            lines_html,
            content
        )

        content = self._process_dynamic_placeholders(self, content=content)

        return content