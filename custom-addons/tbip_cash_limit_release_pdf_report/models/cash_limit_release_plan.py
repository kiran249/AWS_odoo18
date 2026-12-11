from odoo import models, fields, api, _
import re
import logging

_logger = logging.getLogger(__name__)


class CashLimitReleasePlan(models.Model):
    _inherit = 'cash.limit.release.plan'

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
             'No table placeholder needed — this model has no line items, '
             'just reference individual fields directly, e.g. '
             '{{object.release_amount}}, {{object.month_selection}}.'
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'cash.limit.release.plan'

    def _get_report_title(self):
        self.ensure_one()
        if self.type == 'revenue':
            return _('Cash Limit Release Plan (Revenue)')
        return _('Cash Limit Release Plan (Expenditure)')

    # ─────────────────────────────────────────────
    # Generic dynamic placeholder processor
    # (with Selection field label resolution)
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

                # Resolve Selection fields to their label, not raw key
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
    # Default summary layout (fallback when
    # cash_plan_content hasn't been authored yet)
    # ─────────────────────────────────────────────
    def _get_default_summary_html(self):
        self.ensure_one()

        def fmt(val):
            try:
                return f"{val:,.2f}" if val else "0.00"
            except Exception:
                return "0.00"

        def selection_label(field_name):
            value = getattr(self, field_name)
            if not value:
                return ''
            selection = self.fields_get([field_name])[field_name].get('selection', [])
            return dict(selection).get(value, value)

        def row(label, value):
            return f'''
                <tr>
                    <td style="padding:6px 10px; font-weight:bold; width:35%; background:#f7f7f7;">{label}</td>
                    <td style="padding:6px 10px;">{value}</td>
                </tr>
            '''

        html = '<div style="margin-top:10px; font-size:11px;">'
        html += '<table style="width:100%; border-collapse:collapse;" border="1">'

        html += row('Reference', self.name or '')
        html += row('Fiscal Year', self.fiscal_year_id.display_name if self.fiscal_year_id else '')
        html += row('Organisation', self.segment1.display_name if self.segment1 else '')
        html += row('Tier', selection_label('tier'))
        html += row('Plan Type', selection_label('type'))
        html += row('Month', selection_label('month_selection'))
        html += row('From Date', self.date_from.strftime('%d/%m/%Y') if self.date_from else '')
        html += row('To Date', self.date_to.strftime('%d/%m/%Y') if self.date_to else '')
        html += row('Status', selection_label('state'))
        html += row('Linked Monthly Cash Plan', self.monthly_cash_plan_id.display_name if self.monthly_cash_plan_id else '')

        html += '</table>'

        html += '<table style="width:100%; border-collapse:collapse; margin-top:15px;" border="1">'
        html += '<thead style="background:#f0f0f0;"><tr><th colspan="2" style="padding:6px 10px; text-align:left;">Amounts</th></tr></thead>'
        html += row('Monthly Planned Amount', fmt(self.monthly_planned_amount))
        html += row('Previous Release Amount', fmt(self.utilised_amount))
        html += row('Previous Plan Carry Forward', fmt(self.previous_pending_amount))
        html += row('Current Release Amount', fmt(self.release_amount))
        html += row('Unreleased Amount', fmt(self.variance_amount))
        html += row('Utilized Amount', fmt(self.weekly_utilized_amount))
        html += row('Available Balance for Payment', fmt(self.weekly_balance))
        if self.tier == 'tier2':
            html += row('Tier 1 Release Amount', fmt(self.tier1_release_amount))
        html += '</table>'

        html += '</div>'

        return html
    
    # ─────────────────────────────────────────────
    # Orchestrator — no table to inject, just the
    # generic dynamic placeholder pass over content
    # ─────────────────────────────────────────────
    def _process_cash_plan_report_content(self):
        self.ensure_one()
        content = self.cash_plan_content or ""
        return self._process_dynamic_placeholders(self, content=content)