from odoo import api, models, fields, _


class ProjectFinancialProgressReportWizard(models.TransientModel):
    _name = 'project.financial.progress.report.wizard'
    _inherit = ['project.report.mixin']
    _description = 'Project Financial Progress Report Wizard'

    _report_title = 'Project Financial Progress'
    _report_content_field = 'financial_progress_content'
    _report_action = 'tbip_project_report.action_report_project_financial_progress'
    _report_filename = 'Project_Financial_Progress'

    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string='Fiscal Year', required=True,
        default=lambda self: self.env['account.fiscal.year'].search(
            [('date_from', '<=', fields.Date.today()),
             ('date_to', '>=', fields.Date.today())], limit=1))
    # Organisations only (segment1 plan), as on the project form.
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Sub units are included.")
    implementing_agency_id = fields.Many2one(
        'account.analytic.account', string='Implementing Agency',
        domain="[('plan_id.segments', '=', 'segment1')]")
    ongoing_only = fields.Boolean(
        string='Ongoing Projects Only', default=True,
        help="Only approved projects.")
    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'project.financial.progress.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.financial_progress_content}}
    financial_progress_content = fields.Char(string='Financial Progress Table')
    # Filter labels for the template header ("All" when the filter is empty).
    organization_label = fields.Char(
        string='Organization (Label)', compute='_compute_filter_labels')
    agency_label = fields.Char(
        string='Implementing Agency (Label)', compute='_compute_filter_labels')
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_labels')

    @api.depends('fiscal_year_id', 'department_id', 'implementing_agency_id', 'ongoing_only')
    def _compute_filter_labels(self):
        for rec in self:
            rec.organization_label = rec.department_id.display_name or _('All')
            rec.agency_label = rec.implementing_agency_id.display_name or _('All')
            rec.filter_label = rec._build_filter_label(
                ['fiscal_year_id', 'department_id', 'implementing_agency_id', 'ongoing_only'])

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_projects(self):
        domain = []
        if self.department_id:
            domain.append(('department_id', 'child_of', self.department_id.id))
        if self.implementing_agency_id:
            domain.append(('implementing_agency_id', '=', self.implementing_agency_id.id))
        if self.ongoing_only:
            domain.append(('state', '=', 'approved'))
        return self.env['project.project'].search(domain, order='project_code, name')

    def _get_actual_in_year(self, project):
        """Posted bills of the project dated in the selected fiscal year."""
        fy = self.fiscal_year_id
        # Only a total is printed. The project is visible to the user, its
        # bills may belong to another organisation's restricted entries.
        bills = project.sudo()._get_project_bill_lines(states=['posted']).mapped('move_id')
        bills = bills.filtered(
            lambda b: b.invoice_date and fy.date_from <= b.invoice_date <= fy.date_to)
        return sum(bills.mapped('amount_total'))

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Project Code'), 'code', 'text'),
            (_('Project'), 'name', 'text'),
            (_('Organization'), 'organization', 'text'),
            (_('Implementing Agency'), 'agency', 'text'),
            (_('Total Cost Estimate'), 'cost_estimate', 'amount'),
            (_('Planned (Year)'), 'planned', 'amount'),
            (_('Actual (Year)'), 'actual', 'amount'),
            (_('Variance'), 'variance', 'amount'),
            (_('% Achieved'), 'achieved', 'percent'),
            (_('Cumulative Billed'), 'billed', 'amount'),
            (_('Payments Made'), 'paid', 'amount'),
            (_('Pending Payments'), 'pending', 'amount'),
            (_('Remaining'), 'remaining', 'amount'),
        ]

    def _get_sections(self):
        self.ensure_one()
        rows = []
        for no, p in enumerate(self._get_projects(), start=1):
            planned = sum(p.year_breakdown_ids.filtered(
                lambda l: l.fiscal_year_id == self.fiscal_year_id).mapped('amount'))
            actual = self._get_actual_in_year(p)
            rows.append({
                'no': no,
                'code': p.project_code or '',
                'name': p.name or '',
                'organization': p.department_id.display_name or '',
                'agency': p.implementing_agency_id.display_name or '',
                'cost_estimate': p.cost_estimate_total,
                'planned': planned,
                'actual': actual,
                'variance': planned - actual,
                'achieved': self._percent(actual, planned),
                'billed': p.billed_amount,
                'paid': p.payments_made,
                'pending': p.payments_pending,
                'remaining': p.cost_estimate_total - p.billed_amount,
            })
        totals = self._sum_totals(rows, (
            'cost_estimate', 'planned', 'actual', 'variance',
            'billed', 'paid', 'pending', 'remaining'))
        totals['achieved'] = self._percent(totals['actual'], totals['planned'])
        return [{'title': None, 'rows': rows, 'totals': totals}]
