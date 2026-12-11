from markupsafe import Markup

from odoo import models, fields, api, _
import re
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    monetisation_report_body = fields.Html(
        string='Report Content', sanitize=False, translate=True,
        help='Author the PDF layout here using placeholders like '
             '{{object.field_name}}, <t t-out="object.field_name"></t>, '
             'or <t t-field="object.field_name"/>. '
             'Use {{object.orderlines_content}} for the Asset Lines table.'
    )

    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_id.model', '=', 'sale.order')]",
        help='Select a PDF template to load its content into the report body. '
             'The loaded content can still be edited before printing.',
    )

    # Placeholder fields — no data, replaced by generated tables at render time
    orderlines_content = fields.Char(string="Orderline content")
    annex_documents_content = fields.Char(string="Annex — Authorization Documents")
    annex_contracts_content = fields.Char(string="Annex — Contracts")
    annex_schedule_content = fields.Char(string="Annex — Payment Schedule")
    annex_segments_content = fields.Char(string="Annex — Segments")

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'sale.order'

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.monetisation_report_body = self._normalise_template_html(
                    rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        """Strip full-document wrappers so only the body content remains."""
        if not html:
            return html
        for pattern in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>',
                        r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(pattern, '', html)
        return html.strip()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('pdf_template_id') and not vals.get('monetisation_report_body'):
                template = self.env['pdf.template'].browse(vals['pdf_template_id'])
                vals['monetisation_report_body'] = \
                    self._normalise_template_html(template.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'monetisation_report_body' not in vals:
            template = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['monetisation_report_body'] = \
                self._normalise_template_html(template.body_html) or ''
        return super().write(vals)
    
    def _monetisation_report_title(self):
        self.ensure_one()
        if self.monetisation_type == 'sale':
            return _('Asset Sale Agreement')
        if self.monetisation_type == 'rental':
            return _('Asset Rental Agreement')
        if self.monetisation_type == 'lease':
            return _('Asset Lease Agreement')
        return _('Asset Monetisation')

    # ─────────────────────────────────────────────
    # Generic dynamic placeholder processor
    # ─────────────────────────────────────────────
    def _process_dynamic_placeholders(self, record_object, content=None):
        if not self.monetisation_report_body and not content:
            return ''
        content = content or self.monetisation_report_body

        def get_field_value(obj, field_path):
            try:
                current = obj.sudo()
                field = None
                last_record = None
                value = None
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

                # Selection fields: print the label, not the technical key
                if field.type == 'selection' and last_record:
                    selection = dict(field._description_selection(last_record.env))
                    return selection.get(value, '') or ''

                if hasattr(value, 'display_name'):
                    return value.display_name or ''

                if isinstance(value, (list, tuple)):
                    return ', '.join([
                        getattr(x, 'display_name', getattr(x, 'name', ''))
                        for x in value
                    ])

                if field.type == 'date' and value:
                    return value.strftime('%d/%m/%Y')

                if field.type == 'datetime' and value:
                    return value.strftime('%d/%m/%Y %H:%M')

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
    # Segment visibility — SAME logic as get_views on
    # sale.order, so the PDF always matches the UI.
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
    # Shared formatting helpers
    # ─────────────────────────────────────────────
    @staticmethod
    def _fmt(val):
        try:
            return f"{float(val or 0):,.2f}"
        except Exception:
            return "0.00"

    @staticmethod
    def _get_display(rec_field):
        return rec_field.sudo().display_name if rec_field else ''

    # ─────────────────────────────────────────────
    # Annex 1 — Asset Lines (order_line)
    # ─────────────────────────────────────────────
   
        # ─────────────────────────────────────────────
    # Analytic distribution → readable labels
    # ─────────────────────────────────────────────
    def _analytic_labels(self, line):
        dist = getattr(line, 'analytic_distribution', None) or {}
        if not dist:
            return ''
        Account = self.env['account.analytic.account'].sudo()
        parts = []
        for key, pct in dist.items():
            ids = [int(i) for i in str(key).split(',') if i.strip().isdigit()]
            names = ', '.join(Account.browse(ids).exists().mapped('display_name'))
            if names:
                parts.append(f'{names} ({self._fmt(pct)}%)')
        return '<br/>'.join(parts)

    # ─────────────────────────────────────────────
    # Order Lines table (order_line)
    # ─────────────────────────────────────────────
    def _get_orderline_html(self):
        self.ensure_one()

        records = self.order_line.filtered(
            lambda l: not l.display_type).sorted(key=lambda r: (r.sequence, r.id))
        if not records:
            return "<p>No Order Lines</p>"

        fmt = self._fmt
        cur = self.currency_id.name or ''
        SOL = self.env['sale.order.line']
        sel = SOL._fields['asset_state'].selection if 'asset_state' in SOL._fields else []
        state_sel = dict(sel(SOL) if callable(sel) else sel or [])

        html = """
        <div style="margin-top:10px; margin-bottom:10px; font-size:9px;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:3px; text-align:left;  width:10%;">Asset</th>
                        <th style="padding:3px; text-align:right; width:8%;">Book Value</th>
                        <th style="padding:3px; text-align:left;  width:8%;">Ownership</th>
                        <th style="padding:3px; text-align:left;  width:7%;">Asset Status</th>
                        <th style="padding:3px; text-align:left;  width:10%;">Product</th>
                        <th style="padding:3px; text-align:left;  width:9%;">Variant</th>
                        <th style="padding:3px; text-align:left;  width:11%;">Analytic Distribution</th>
                        <th style="padding:3px; text-align:right; width:6%;">Quantity</th>
                        <th style="padding:3px; text-align:left;  width:6%;">UOM</th>
                        <th style="padding:3px; text-align:right; width:6%;">Lead Time</th>
                        <th style="padding:3px; text-align:right; width:7%;">Unit Price</th>
                        <th style="padding:3px; text-align:left;  width:6%;">Taxes</th>
                        <th style="padding:3px; text-align:right; width:6%;">Subtotal</th>
                    </tr>
                </thead>
                <tbody>
        """

        total_book = 0.0
        for rec in records:
            asset = rec.asset_id
            asset_label = ''
            if asset:
                asset_label = ' — '.join(
                    [x for x in [asset.code or '', asset.name or ''] if x])

            book_value = rec.asset_book_value or 0.0
            total_book += book_value

            uom = (getattr(rec, 'product_uom_id', False)
                   or getattr(rec, 'product_uom', False))
            taxes = ', '.join(rec.tax_id.mapped('name')) if rec.tax_id else ''

            html += "<tr>"
            html += f'<td style="padding:3px;">{asset_label}</td>'
            html += f'<td style="text-align:right; padding:3px;">{fmt(book_value)}</td>'
            html += f'<td style="padding:3px;">{self._get_display(rec.asset_organization)}</td>'
            html += f'<td style="padding:3px;">{state_sel.get(rec.asset_state, "") or ""}</td>'
            html += f'<td style="padding:3px;">{self._get_display(rec.product_template_id)}</td>'
            html += f'<td style="padding:3px;">{self._get_display(rec.product_id)}</td>'
            html += f'<td style="padding:3px;">{self._analytic_labels(rec)}</td>'
            html += f'<td style="text-align:right; padding:3px;">{fmt(rec.product_uom_qty)}</td>'
            html += f'<td style="padding:3px;">{self._get_display(uom)}</td>'
            html += f'<td style="text-align:right; padding:3px;">{fmt(rec.customer_lead)}</td>'
            html += f'<td style="text-align:right; padding:3px;">{fmt(rec.price_unit)}</td>'
            html += f'<td style="padding:3px;">{taxes}</td>'
            html += f'<td style="text-align:right; padding:3px;">{fmt(rec.price_subtotal)}</td>'
            html += "</tr>"

        # ── Totals row ──
        html += '<tr style="font-weight:bold; background:#f7f7f7;">'
        html += '<td style="padding:3px;">Total</td>'
        html += f'<td style="text-align:right; padding:3px;">{fmt(total_book)}</td>'
        html += '<td colspan="10"></td>'
        html += f'<td style="text-align:right; padding:3px;">{fmt(self.amount_untaxed)}</td>'
        html += "</tr>"

        html += f"""
                </tbody>
            </table>
            <table style="width:100%; border-collapse:collapse; margin-top:6px;" border="0">
                <tr>
                    <td style="width:65%;"></td>
                    <td style="text-align:right; padding:2px 4px;">Untaxed Amount ({cur})</td>
                    <td style="text-align:right; padding:2px 4px; width:15%;">{fmt(self.amount_untaxed)}</td>
                </tr>
                <tr>
                    <td></td>
                    <td style="text-align:right; padding:2px 4px;">Taxes</td>
                    <td style="text-align:right; padding:2px 4px;">{fmt(self.amount_tax)}</td>
                </tr>
                <tr style="font-weight:bold;">
                    <td></td>
                    <td style="text-align:right; padding:2px 4px;">Total</td>
                    <td style="text-align:right; padding:2px 4px;">{fmt(self.amount_total)}</td>
                </tr>
            </table>
        </div>
        """

        return html

    # ─────────────────────────────────────────────
    # Annex 2 — Authorization Documents
    # ─────────────────────────────────────────────
    def _get_documents_html(self):
        self.ensure_one()

        # records = self.monetisation_document_ids.sorted(
        #     key=lambda r: (r.sequence, r.id))

        # if not records:
        #     return "<p>No Authorization Documents</p>"

        # html = """
        # <div style="margin-top:10px; margin-bottom:10px; font-size:10px;">
        #     <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
        #         <thead style="background:#f0f0f0;">
        #             <tr>
        #                 <th style="padding:4px; text-align:left; width:8%;">Sequence</th>
        #                 <th style="padding:4px; text-align:left; width:26%;">Document</th>
        #                 <th style="padding:4px; text-align:left; width:32%;">Description</th>
        #                 <th style="padding:4px; text-align:left; width:20%;">File</th>
        #                 <th style="padding:4px; text-align:left; width:14%;">Expiry Date</th>
        #             </tr>
        #         </thead>
        #         <tbody>
        # """

        # for rec in records:
        #     expiry = rec.expiry_date.strftime('%d/%m/%Y') if rec.expiry_date else ''
        #     html += "<tr>"
        #     html += f'<td style="padding:4px;">{rec.sequence or ""}</td>'
        #     html += f'<td style="padding:4px;">{rec.name or ""}</td>'
        #     html += f'<td style="padding:4px;">{rec.description or ""}</td>'
        #     html += f'<td style="padding:4px;">{rec.file_name or ""}</td>'
        #     html += f'<td style="padding:4px;">{expiry}</td>'
        #     html += "</tr>"

        # html += """
        #         </tbody>
        #     </table>
        # </div>
        # """

        return None

    # ─────────────────────────────────────────────
    # Annex 3 — Rental / Lease Contracts
    # ─────────────────────────────────────────────
    def _get_contracts_html(self):
        self.ensure_one()

        records = self.rental_contract_ids
        if not records:
            return "<p>No Contracts</p>"

        fmt = self._fmt
        Contract = self.env['rental.order.contract']
        status_sel = dict(Contract._fields['contract_status'].selection)
        unit_sel = dict(Contract._fields['periodicity_unit'].selection)

        html = """
        <div style="margin-top:10px; margin-bottom:10px; font-size:10px;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:4px; text-align:left; width:12%;">Reference</th>
                        <th style="padding:4px; text-align:left; width:16%;">Counterparty</th>
                        <th style="padding:4px; text-align:left; width:18%;">Asset</th>
                        <th style="padding:4px; text-align:right; width:8%;">Qty</th>
                        <th style="padding:4px; text-align:right; width:11%;">Unit Price</th>
                        <th style="padding:4px; text-align:left; width:10%;">Unit</th>
                        <th style="padding:4px; text-align:left; width:9%;">Start</th>
                        <th style="padding:4px; text-align:left; width:9%;">End</th>
                        <th style="padding:4px; text-align:left; width:7%;">Status</th>
                    </tr>
                </thead>
                <tbody>
        """

        total_price = 0.0
        for rec in records:
            total_price += rec.unit_price or 0.0
            asset_label = ''
            if rec.asset_id:
                asset_label = ' — '.join([
                    x for x in [rec.asset_id.code or '', rec.asset_id.name or '']
                    if x])
            start = rec.date_start.strftime('%d/%m/%Y') if rec.date_start else ''
            end = rec.date_end.strftime('%d/%m/%Y') if rec.date_end else ''

            html += "<tr>"
            html += f'<td style="padding:4px;">{rec.reference_no or ""}</td>'
            html += f'<td style="padding:4px;">{self._get_display(rec.partner_id)}</td>'
            html += f'<td style="padding:4px;">{asset_label}</td>'
            html += f'<td style="text-align:right; padding:4px;">{fmt(rec.qty)}</td>'
            html += f'<td style="text-align:right; padding:4px;">{fmt(rec.unit_price)}</td>'
            html += f'<td style="padding:4px;">{unit_sel.get(rec.periodicity_unit, "") or ""}</td>'
            html += f'<td style="padding:4px;">{start}</td>'
            html += f'<td style="padding:4px;">{end}</td>'
            html += f'<td style="padding:4px;">{status_sel.get(rec.contract_status, "") or ""}</td>'
            html += "</tr>"

        html += '<tr style="font-weight:bold; background:#f7f7f7;">'
        html += '<td colspan="4" style="padding:4px; text-align:right;">Total</td>'
        html += f'<td style="text-align:right; padding:4px;">{fmt(total_price)}</td>'
        html += '<td colspan="4"></td>'
        html += "</tr>"

        html += """
                </tbody>
            </table>
        </div>
        """

        return html

    # ─────────────────────────────────────────────
    # Annex 4 — Payment Schedule (asset.payment.schedule
    # on the invoices generated from this order)
    # ─────────────────────────────────────────────
    def _get_payment_schedule_html(self):
        self.ensure_one()

        if not self.invoice_ids:
            return "<p>No Payment Schedule</p>"

        Schedule = self.env['asset.payment.schedule'].sudo()
        records = Schedule.search(
            [('move_id', 'in', self.invoice_ids.ids)], order='due_date, id')

        if not records:
            return "<p>No Payment Schedule</p>"

        fmt = self._fmt

        html = """
        <div style="margin-top:10px; margin-bottom:10px; font-size:10px;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:4px; text-align:left; width:8%;">No.</th>
                        <th style="padding:4px; text-align:left; width:24%;">Invoice</th>
                        <th style="padding:4px; text-align:left; width:18%;">Due Date</th>
                        <th style="padding:4px; text-align:right; width:18%;">Amount</th>
                        <th style="padding:4px; text-align:left; width:16%;">Status</th>
                        <th style="padding:4px; text-align:left; width:16%;">Note</th>
                    </tr>
                </thead>
                <tbody>
        """

        total = 0.0
        for rec in records:
            total += rec.amount or 0.0
            due = rec.due_date.strftime('%d/%m/%Y') if rec.due_date else ''
            html += "<tr>"
            html += f'<td style="padding:4px;">{rec.sequence or ""}</td>'
            html += f'<td style="padding:4px;">{rec.invoice_reference or ""}</td>'
            html += f'<td style="padding:4px;">{due}</td>'
            html += f'<td style="text-align:right; padding:4px;">{fmt(rec.amount)}</td>'
            html += f'<td style="padding:4px;">{rec.note or ""}</td>'
            html += "</tr>"

        html += '<tr style="font-weight:bold; background:#f7f7f7;">'
        html += '<td colspan="3" style="padding:4px; text-align:right;">Total</td>'
        html += f'<td style="text-align:right; padding:4px;">{fmt(total)}</td>'
        html += '<td colspan="2"></td>'
        html += "</tr>"

        html += """
                </tbody>
            </table>
        </div>
        """

        return html

    # ─────────────────────────────────────────────
    # Annex 5 — Segments (only company-allowed plans
    # that carry a value on this order)
    # ─────────────────────────────────────────────
    def _get_segments_html(self):
        self.ensure_one()

        columns = self._get_visible_segment_columns()
        rows = [
            (col['label'], self._get_display(getattr(self, col['field_name'], False)))
            for col in columns
            if getattr(self, col['field_name'], False)
        ]

        if not rows:
            return "<p>No Segments</p>"

        html = """
        <div style="margin-top:10px; margin-bottom:10px; font-size:10px;">
            <table style="width:60%; border-collapse:collapse;" border="1">
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:4px; text-align:left; width:40%;">Segment</th>
                        <th style="padding:4px; text-align:left; width:60%;">Value</th>
                    </tr>
                </thead>
                <tbody>
        """

        for label, value in rows:
            html += "<tr>"
            html += f'<td style="padding:4px;">{label}</td>'
            html += f'<td style="padding:4px;">{value}</td>'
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
    _ANNEX_TO_SOURCE = {
        'orderlines_content': '_get_orderline_html',
       
    }

    def _process_monetisation_content(self):
        self.ensure_one()

        content = self.monetisation_report_body or ""

        for field_name, method_name in self._ANNEX_TO_SOURCE.items():
            try:
                annex_html = getattr(self, method_name)()
            except Exception as e:
                _logger.warning(
                    "_process_monetisation_content: error rendering %s: %s",
                    field_name, e)
                annex_html = ''

            content = re.sub(
                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',
                annex_html,
                content
            )
            content = re.sub(
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*>.*?</t>',
                annex_html,
                content,
                flags=re.DOTALL
            )
            content = re.sub(
                rf'<t[^>]*t-out="object\.{field_name}"[^>]*/>',
                annex_html,
                content
            )

        content = self._process_dynamic_placeholders(self, content=content)

        return Markup(content or '')

    # ─────────────────────────────────────────────
    # Print action
    # ─────────────────────────────────────────────
    def action_print_monetisation_report(self):
        self.ensure_one()
        return self.env.ref(
            'tbip_asset_monetisation_pdf_report'
            '.action_asset_monetisation_pdf_report'
        ).report_action(self)