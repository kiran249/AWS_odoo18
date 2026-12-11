from odoo import api, models, fields, _
from odoo.exceptions import ValidationError


class ProjectProfileListReportWizard(models.TransientModel):
    _name = 'project.profile.list.report.wizard'
    _inherit = ['project.report.mixin']
    _description = 'Project Profile List Report Wizard'

    _report_title = 'Project Profile List'
    _report_content_field = 'profile_list_content'
    _report_action = 'tbip_project_report.action_report_project_profile_list'
    _report_filename = 'Project_Profile_List'

    # Organisations only (segment1 plan), as on the project form.
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Sub units are included.")
    implementing_agency_id = fields.Many2one(
        'account.analytic.account', string='Implementing Agency',
        domain="[('plan_id.segments', '=', 'segment1')]")
    funding_agency_id = fields.Many2one(
        'account.analytic.account', string='Funding Source',
        domain="funding_source_domain")
    funding_source_domain = fields.Json(compute='_compute_funding_source_domain')
    project_category_id = fields.Many2one('project.category', string='Category')
    priority_classification = fields.Selection([
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low'),
    ], string='Priority')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
    ], string='Status', help="Leave empty for all statuses.")
    approval_date_from = fields.Date(string='Approval Date From')
    approval_date_to = fields.Date(string='Approval Date To')

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'project.profile.list.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.profile_list_content}}
    profile_list_content = fields.Char(string='Project Profile Table')
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_label')

    _filter_fields = ['department_id', 'implementing_agency_id', 'funding_agency_id',
                      'project_category_id', 'priority_classification', 'state',
                      'approval_date_from', 'approval_date_to']

    def _compute_funding_source_domain(self):
        plan = self.env.company.project_funding_plan_id
        for rec in self:
            rec.funding_source_domain = [('plan_id', '=', plan.id)] if plan else []

    @api.depends(*_filter_fields)
    def _compute_filter_label(self):
        for rec in self:
            rec.filter_label = rec._build_filter_label(rec._filter_fields)

    @api.constrains('approval_date_from', 'approval_date_to')
    def _check_dates(self):
        for rec in self:
            if rec.approval_date_from and rec.approval_date_to \
                    and rec.approval_date_from > rec.approval_date_to:
                raise ValidationError(_("Approval Date From must be before Approval Date To."))

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_projects(self):
        domain = []
        if self.department_id:
            domain.append(('department_id', 'child_of', self.department_id.id))
        if self.implementing_agency_id:
            domain.append(('implementing_agency_id', '=', self.implementing_agency_id.id))
        if self.funding_agency_id:
            domain.append(('funding_agency_id', '=', self.funding_agency_id.id))
        if self.project_category_id:
            domain.append(('project_category_id', '=', self.project_category_id.id))
        if self.priority_classification:
            domain.append(('priority_classification', '=', self.priority_classification))
        if self.state:
            domain.append(('state', '=', self.state))
        if self.approval_date_from:
            domain.append(('approval_date', '>=', self.approval_date_from))
        if self.approval_date_to:
            domain.append(('approval_date', '<=', self.approval_date_to))
        return self.env['project.project'].search(domain, order='project_code, name')

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Project Code'), 'code', 'text'),
            (_('Project'), 'name', 'text'),
            (_('Organization'), 'organization', 'text'),
            (_('Implementing Agency'), 'agency', 'text'),
            (_('Funding Source'), 'funding', 'text'),
            (_('Category'), 'category', 'text'),
            (_('Priority'), 'priority', 'text'),
            (_('Status'), 'status', 'text'),
            (_('Admin. Approval No.'), 'admin_approval', 'text'),
            (_('Approval Date'), 'approval_date', 'date'),
            (_('Total Cost Estimate'), 'cost_estimate', 'amount'),
            (_('Utilized'), 'utilized', 'amount'),
            (_('% Utilization'), 'utilization', 'percent'),
        ]

    def _get_sections(self):
        self.ensure_one()
        rows = []
        for no, p in enumerate(self._get_projects(), start=1):
            # Utilization: amount billed on the project against its cost estimate.
            rows.append({
                'no': no,
                'code': p.project_code or '',
                'name': p.name or '',
                'organization': p.department_id.display_name or '',
                'agency': p.implementing_agency_id.display_name or '',
                'funding': p.funding_agency_id.display_name or '',
                'category': p.project_category_id.name or '',
                'priority': self._selection_label(p, 'priority_classification'),
                'status': self._selection_label(p, 'state'),
                'admin_approval': p.admin_approval_number or '',
                'approval_date': p.approval_date,
                'cost_estimate': p.cost_estimate_total,
                'utilized': p.billed_amount,
                'utilization': self._percent(p.billed_amount, p.cost_estimate_total),
            })
        totals = self._sum_totals(rows, ('cost_estimate', 'utilized'))
        totals['utilization'] = self._percent(totals['utilized'], totals['cost_estimate'])
        return [{'title': None, 'rows': rows, 'totals': totals}]
