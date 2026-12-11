from collections import OrderedDict

from odoo import models, fields, _

from .project_investment_report_base import GOVERNMENT_LEVELS


class ProjectGrantFinancedReportWizard(models.TransientModel):
    """Programs and projects financed by specific grants from the central
    level to the local level, from the budget proposals on the projects.

    Grant: the project's funding source (or one of its funding ratios) is
    one of the Grant Funding Sources. Local level: the project organisation
    is provincial or district (Type of Government on the segment)."""
    _name = 'project.grant.financed.report.wizard'
    _inherit = ['project.investment.report.base']
    _description = 'Grant-Financed Programs Report Wizard'

    _report_title = 'Grant-Financed Programs and Projects'
    _report_content_field = 'grant_financed_content'
    _report_action = 'tbip_project_report.action_report_project_grant_financed'
    _report_filename = 'Grant_Financed_Programs'

    grant_source_ids = fields.Many2many(
        'account.analytic.account', 'project_grant_report_source_rel', 'wizard_id', 'res_id', string='Grant Funding Sources',
        domain="funding_source_domain",
        default=lambda self: self._default_grant_sources(),
        help="Funding sources treated as grants (sub sources included).")
    funding_source_domain = fields.Json(compute='_compute_funding_source_domain')
    government_level = fields.Selection(
        [('local', 'Local (Provincial and District)')] + GOVERNMENT_LEVELS + [('all', 'All')],
        string='Government Level', default='local', required=True)

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'project.grant.financed.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.grant_financed_content}}
    grant_financed_content = fields.Char(string='Grant-Financed Table')

    _filter_fields = ['fiscal_year_id', 'department_id', 'government_level',
                      'grant_source_ids', 'include_draft']

    def _default_grant_sources(self):
        plan = self.env.company.project_funding_plan_id
        if not plan:
            return self.env['account.analytic.account']
        return self.env['account.analytic.account'].search([
            ('plan_id', '=', plan.id),
            ('parent_id', '=', False),
            ('name', 'ilike', 'grant'),
        ])

    def _compute_funding_source_domain(self):
        plan = self.env.company.project_funding_plan_id
        for rec in self:
            rec.funding_source_domain = [('plan_id', '=', plan.id)] if plan else []

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_grant_projects(self):
        domain = []
        if self.grant_source_ids:
            ids = self.grant_source_ids.ids
            domain = ['|', ('funding_agency_id', 'child_of', ids),
                      ('funding_ratio_ids.funding_agency_id', 'child_of', ids)]
        projects = self._get_projects(domain)
        if self.government_level == 'all':
            return projects
        levels = ('2', '3') if self.government_level == 'local' else (self.government_level,)
        return projects.filtered(
            lambda p: self._get_government_level(p.department_id) in levels)

    def _get_local_unit(self, organization):
        """Top organisation of the project (province, ministry...)."""
        org = organization.sudo()
        while org.parent_id:
            org = org.parent_id
        return org

    def _get_summary_columns(self):
        fy, fy1, fy2 = self._get_year_labels()
        return [
            (_('No'), 'no', 'no'),
            (_('Organization'), 'organization', 'text'),
            (_('Government Level'), 'level', 'text'),
            (_('Number of Projects'), 'count', 'int'),
            (_('Total Cost Estimate'), 'cost_estimate', 'amount'),
            (_('Proposed %s') % fy, 'fy', 'amount'),
            (_('Proposed %s') % fy1, 'fy1', 'amount'),
            (_('Proposed %s') % fy2, 'fy2', 'amount'),
        ]

    def _get_sections(self):
        self.ensure_one()
        levels = dict(GOVERNMENT_LEVELS)
        groups = OrderedDict()
        for project in self._get_grant_projects().sorted(
                lambda p: (self._get_local_unit(p.department_id).code or '', p.project_code or '')):
            unit = self._get_local_unit(project.department_id)
            groups.setdefault(unit, self.env['project.project'])
            groups[unit] |= project

        sections, summary = [], []
        for no, (unit, projects) in enumerate(groups.items(), start=1):
            section = self._make_section(unit.display_name or _('No Organization'), projects)
            sections.append(section)
            summary.append(dict(
                section['totals'], no=no,
                organization=unit.display_name or '',
                level=levels.get(self._get_government_level(unit), ''),
                count=len(projects)))
        summary_section = {
            'title': _('Summary by Organization'),
            'rows': summary,
            'columns': self._get_summary_columns(),
            'totals': self._sum_totals(summary, ('count', 'cost_estimate', 'fy', 'fy1', 'fy2')),
        }
        return [summary_section] + sections
