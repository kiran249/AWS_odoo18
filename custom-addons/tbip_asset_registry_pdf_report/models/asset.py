import logging
import re

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

REPORT_XMLID = 'tbip_asset_registry_pdf_report.action_asset_pdf_report'

# ---------------------------------------------------------------------------
# Shared PDF table styles (same as the Revenue Shortfall / Budget Statement
# PDFs: every th/td carries its own border so the grid renders correctly in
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
TOTAL_ROW_STYLE = 'font-weight:bold; background:#e8e8e8; page-break-inside:avoid;'
DATA_ROW_STYLE = 'page-break-inside:avoid;'

# Monetary display format (K / M / B) - same keys as tbip_monetary_formatter
# and the Revenue Shortfall PDF. Format / scaling arrive in the report context
# from asset_pdf_report_format.js.
MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1, 'suffix': ''},
    'k': {'divisor': 1000, 'suffix': 'K'},
    'm': {'divisor': 1000000, 'suffix': 'M'},
    'b': {'divisor': 1000000000, 'suffix': 'B'},
}
MONETARY_SCALINGS = ('fixed', 'threshold')
MONETARY_SCALING_PARAM = 'tbip_monetary_formatter.monetary_scaling'


class Asset(models.Model):
    _name = 'asset.asset'
    _inherit = ['asset.asset', 'pdf.template.mixin']

    # ------------------------------------------------------------------
    # Fields
    # ------------------------------------------------------------------
    asset_report_content = fields.Html(
        string='HTML Report',
        sanitize=False,
        copy=True,
        help="Report body printed by 'Print PDF'. Selecting a PDF Template "
             "loads its body here; it can then be edited per asset. Use "
             "{{object.field}} placeholders for asset data.",
    )
    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_id.model', '=', model_name)]",
    )

    # Dummy Char fields - appear in the dynamic placeholder picker (/dy)
    # and are replaced by rendered tables at print time.
    asset_schedule_content = fields.Char(string='Depreciation Schedule Table')
    asset_components_content = fields.Char(string='Components Table')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = self._name

    # ------------------------------------------------------------------
    # Template selection -> content (same behaviour as Revenue Shortfall)
    # ------------------------------------------------------------------
    @staticmethod
    def _normalise_template_html(html):
        if not html:
            return html
        for p in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>',
                  r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(p, '', html)
        return html.strip()

    def _template_body(self, template_id):
        template = self.env['pdf.template'].browse(template_id)
        return self._normalise_template_html(template.body_html) or ''

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.asset_report_content = self._normalise_template_html(
                    rec.pdf_template_id.body_html)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('pdf_template_id') and not vals.get('asset_report_content'):
                vals['asset_report_content'] = self._template_body(vals['pdf_template_id'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'asset_report_content' not in vals:
            vals['asset_report_content'] = self._template_body(vals['pdf_template_id'])
        return super().write(vals)

    # ------------------------------------------------------------------
    # Monetary formatting (identical rules to the Revenue Shortfall PDF)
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

    def _fmt_money(self, val):
        symbol = self.currency_id.symbol or ''
        return f'{symbol} {self._format_monetary_value(val)}'.strip()

    # ------------------------------------------------------------------
    # Table helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _esc(value):
        return str(escape(value or ''))

    @staticmethod
    def _wrap_report_table(header_cells, body, total_row, page_break_after):
        pb = ' page-break-after:always;' if page_break_after else ''
        return f'''
        <div style="margin-top:10px; margin-bottom:10px;{pb}">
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

    @staticmethod
    def _header_cells(headers):
        return ''.join(
            f'<th style="{TH_STYLE} width:{w}%;">{h}</th>' for h, w in headers)

    # ------------------------------------------------------------------
    # {{object.asset_schedule_content}} -> depreciation schedule
    # ------------------------------------------------------------------
    def _get_asset_schedule_html(self, page_break_after=True):
        self.ensure_one()
        lines = self.sudo().depreciation_line_ids.sorted(
            lambda l: (l.depreciation_date or fields.Date.today(), l.sequence, l.id))
        if not lines:
            return self._empty_message(
                _('No depreciation schedule lines found.'), page_break_after)

        header_cells = self._header_cells([
            (_('#'), 6), (_('Date'), 14), (_('Depreciation'), 18),
            (_('Accumulated'), 18), (_('Remaining Value'), 18),
            (_('Posted'), 8), (_('Move'), 18),
        ])
        body = ''.join(
            f'<tr style="{DATA_ROW_STYLE}">'
            f'<td style="{TD_NUM_STYLE}">{line.sequence}</td>'
            f'<td style="{TD_STYLE}">{self._esc(fields.Date.to_string(line.depreciation_date))}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(line.amount)}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(line.accumulated)}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(line.remaining_value)}</td>'
            f'<td style="{TD_STYLE} text-align:center;">{_("Yes") if line.is_posted else _("No")}</td>'
            f'<td style="{TD_STYLE}">{self._esc(line.move_ref)}</td>'
            f'</tr>'
            for line in lines
        )
        total_row = (
            f'<tr style="{TOTAL_ROW_STYLE}">'
            f'<td style="{TD_STYLE}" colspan="2">{_("Total")}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(sum(lines.mapped("amount")))}</td>'
            f'<td style="{TD_STYLE}" colspan="4"></td></tr>'
        )
        return self._wrap_report_table(header_cells, body, total_row, page_break_after)

    # ------------------------------------------------------------------
    # {{object.asset_components_content}} -> component assets
    # ------------------------------------------------------------------
    def _get_asset_components_html(self, page_break_after=True):
        self.ensure_one()
        components = self.sudo().component_ids
        if not components:
            return self._empty_message(_('No components found.'), page_break_after)

        header_cells = self._header_cells([
            (_('Code'), 16), (_('Name'), 30), (_('Category'), 22),
            (_('Acquisition Cost'), 16), (_('Net Book Value'), 16),
        ])
        body = ''.join(
            f'<tr style="{DATA_ROW_STYLE}">'
            f'<td style="{TD_STYLE}">{self._esc(comp.code)}</td>'
            f'<td style="{TD_STYLE}">{self._esc(comp.name)}</td>'
            f'<td style="{TD_STYLE}">{self._esc(comp.category_id.display_name)}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(comp.acquisition_cost)}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(comp.net_book_value)}</td>'
            f'</tr>'
            for comp in components
        )
        total_row = (
            f'<tr style="{TOTAL_ROW_STYLE}">'
            f'<td style="{TD_STYLE}" colspan="3">{_("Total")}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(sum(components.mapped("acquisition_cost")))}</td>'
            f'<td style="{TD_NUM_STYLE}">{self._fmt_money(sum(components.mapped("net_book_value")))}</td>'
            f'</tr>'
        )
        return self._wrap_report_table(header_cells, body, total_row, page_break_after)

    # ------------------------------------------------------------------
    # Dynamic placeholder processing (same syntax as Revenue Shortfall:
    # {{object.x}}, <t t-out="object.x"/>, <t t-field="object.x"/>)
    # ------------------------------------------------------------------
    def _get_placeholder_value(self, field_path):
        try:
            current = self.sudo()
            field = value = last_record = None
            parts = field_path.split('.')
            for i, part in enumerate(parts):
                if not hasattr(current, '_fields') or part not in current._fields:
                    return ''
                field = current._fields[part]
                if i == len(parts) - 1:
                    last_record = current[:1]
                    value = current[:1][part]
                    break
                current = current[:1][part].sudo()
            if not field:
                return ''
            if field.type == 'binary':
                if not last_record or not value:
                    return ''
                return (f'<img src="/web/image/{last_record._name}/{last_record.id}/'
                        f'{field.name}" style="max-height:80px;"/>')
            if field.type == 'one2many':
                return ''
            if field.type == 'monetary':
                return self._format_monetary_value(value)
            if field.type == 'selection':
                return self._esc(dict(field._description_selection(self.env)).get(value, ''))
            if field.type in ('many2one', 'many2many'):
                return self._esc(', '.join(value.mapped('display_name')))
            if field.type == 'html':
                return str(value or '')
            if value is False or value is None:
                return ''
            if field.type == 'date':
                return fields.Date.to_string(value)
            if field.type == 'datetime':
                return fields.Datetime.to_string(value)
            return self._esc(value)
        except Exception as e:  # never break the whole PDF for one placeholder
            _logger.error("Asset PDF: error reading placeholder %s: %s", field_path, e)
            return ''

    def _process_dynamic_placeholders(self, content):
        if not content:
            return ''
        repl = lambda m: self._get_placeholder_value(m.group(1).strip())
        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', repl, content, flags=re.DOTALL)
        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'<t\s+t-field="object\.([^"]+)"\s*/>', repl, content)
        content = re.sub(r'\{\{\s*object\.([^}]+?)\s*\}\}', repl, content)
        return content

    def _get_table_placeholder_map(self):
        """Table placeholders -> renderer. Extend in other modules to add
        more tables (e.g. acquisition / project details)."""
        return {
            'asset_schedule_content': self._get_asset_schedule_html,
            'asset_components_content': self._get_asset_components_html,
        }

    def _process_asset_report_content(self):
        self.ensure_one()
        content = self.asset_report_content or ''
        placeholder_map = self._get_table_placeholder_map()

        def patterns(field_name):
            return [
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
            ]

      
        positions = {}
        for field_name in placeholder_map:
            starts = [m.start() for p in patterns(field_name)
                      for m in [re.search(p, content, flags=re.DOTALL)] if m]
            if starts:
                positions[field_name] = min(starts)
        last_field = max(positions, key=positions.get) if positions else None

        for field_name in positions:
            html = placeholder_map[field_name](page_break_after=(field_name != last_field))
            for p in patterns(field_name):
                content = re.sub(p, lambda _m, h=html: h, content, flags=re.DOTALL)

        # Markup: content is trusted report HTML, t-out must not escape it.
        return Markup(self._process_dynamic_placeholders(content))