import re

from odoo import api, fields, models

REPORT_XMLID = 'tbip_asset_registry_pdf_report.action_asset_registry_pdf_report'


class AssetRegistryReport(models.Model):
    """HTML template of the Asset Registry PDF.

    Same idea as the "Revenue Shortfall Statement" tab of the Revenue
    Shortfall: the user designs the page in an HTML editor and drops
    dynamic placeholders ({{object.xxx}}) where the asset table and the
    totals must appear. The default template of the company is used when
    printing from the Asset Registry menu.
    """

    _name = 'asset.registry.report'
    _description = 'Asset Registry Report Template'
    _order = 'is_default desc, sequence, id'

    name = fields.Char(required=True, default='Asset Registry Report')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    is_default = fields.Boolean(
        string='Default',
        help='Template used when the Asset Registry PDF is printed from the '
             'Asset Registry menu. One default per company.',
    )
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company,
        help='Leave empty to share the template across companies.',
    )
    report_title = fields.Char(
        string='Report Title', default='Asset Registry Report',
        help='Title printed under the company header.',
    )
    model_name = fields.Char(compute='_compute_model_name')
    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_id.model', '=', model_name)]",
    )
    report_content = fields.Html(string='Report Content', sanitize=False)

    # Dummy Char fields - shown in the dynamic placeholder picker (/dy).
    # Their values are computed at print time from the printed assets.
    asset_registry_content = fields.Char(string='Asset Registry Table')
    asset_count_content = fields.Char(string='Number of Assets')
    total_cost_content = fields.Char(string='Total Acquisition Cost')
    total_depreciated_content = fields.Char(string='Total Accumulated Depreciation')
    total_nbv_content = fields.Char(string='Total Net Book Value')
    group_by_content = fields.Char(string='Grouped By')
    print_date_content = fields.Char(string='Print Date')
    printed_by_content = fields.Char(string='Printed By')

    def _compute_model_name(self):
        for rec in self:
            rec.model_name = self._name

    # ------------------------------------------------------------------
    # PDF template (tbip_master_pdf_templates) - same as Revenue Shortfall
    # ------------------------------------------------------------------
    @staticmethod
    def _normalise_template_html(html):
        if not html:
            return html
        for p in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>',
                  r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(p, '', html)
        return html.strip()

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.report_content = self._normalise_template_html(
                    rec.pdf_template_id.body_html)

    @api.model_create_multi
    def create(self, vals_list):
        for v in vals_list:
            if v.get('pdf_template_id') and not v.get('report_content'):
                t = self.env['pdf.template'].browse(v['pdf_template_id'])
                v['report_content'] = self._normalise_template_html(t.body_html) or ''
        records = super().create(vals_list)
        records.filtered('is_default')._unset_other_defaults()
        return records

    def write(self, vals):
        if vals.get('pdf_template_id') and 'report_content' not in vals:
            t = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['report_content'] = self._normalise_template_html(t.body_html) or ''
        res = super().write(vals)
        if vals.get('is_default') or 'company_id' in vals:
            self.filtered('is_default')._unset_other_defaults()
        return res

    def _unset_other_defaults(self):
        for rec in self:
            others = self.search([
                ('id', '!=', rec.id),
                ('is_default', '=', True),
                ('company_id', '=', rec.company_id.id),
            ])
            if others:
                super(AssetRegistryReport, others).write({'is_default': False})

    @api.model
    def _get_print_template(self):
        """Template used for printing: explicit one from the context, else
        the company default, else the shared default, else any template."""
        template_id = self.env.context.get('asset_registry_template_id')
        if template_id:
            template = self.browse(template_id).exists()
            if template:
                return template
        company = self.env.company
        for domain in (
            [('is_default', '=', True), ('company_id', '=', company.id)],
            [('is_default', '=', True), ('company_id', '=', False)],
            [('company_id', 'in', (company.id, False))],
        ):
            template = self.search(domain, limit=1)
            if template:
                return template
        return self.browse()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_print_preview(self):
        """Print every asset the user can see with this template
        (no list state: no filter / group-by)."""
        self.ensure_one()
        return self.env.ref(REPORT_XMLID).with_context(
            asset_registry_template_id=self.id,
        ).report_action(None, data={'asset_registry': True}, config=False)
