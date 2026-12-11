from odoo import api, models, fields, _

# x_seg_type_of_govt on the organisation segment.
GOVERNMENT_LEVELS = [
    ('1', 'Central'),
    ('2', 'Provincial'),
    ('3', 'District'),
]


class ProjectInvestmentReportBase(models.AbstractModel):
    """Lists of public investment projects for a budget year, from the
    budget proposals captured on the projects: Year-Wise Cost Breakdown
    for FY, FY+1 and FY+2, with the total cost estimate."""
    _name = 'project.investment.report.base'
    _inherit = ['project.report.mixin']
    _description = 'Public Investment Project Report Base'

    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string='Budget Year', required=True,
        default=lambda self: self.env['account.fiscal.year'].search(
            [('date_from', '<=', fields.Date.today()),
             ('date_to', '>=', fields.Date.today())], limit=1))
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Sub units are included.")
    include_draft = fields.Boolean(
        string='Include Draft Proposals',
        help="By default only projects sent for approval or approved are listed.")
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_label')

    _filter_fields = ['fiscal_year_id', 'department_id', 'include_draft']

    @api.depends(lambda self: self._filter_fields)
    def _compute_filter_label(self):
        for rec in self:
            rec.filter_label = rec._build_filter_label(rec._filter_fields)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_base_domain(self):
        domain = []
        if not self.include_draft:
            domain.append(('state', 'in', ('pending_approval', 'approved')))
        if self.department_id:
            domain.append(('department_id', 'child_of', self.department_id.id))
        return domain

    def _get_projects(self, domain=None):
        """Projects with a proposal in the budget year or the two after it."""
        years = self._get_years()
        domain = list(domain or []) + self._get_base_domain() + [
            ('year_breakdown_ids.fiscal_year_id', 'in', [y.id for y in years if y])]
        return self.env['project.project'].search(domain, order='project_code, name')

    def _get_years(self):
        return [self.fiscal_year_id] + self._get_next_fiscal_years(self.fiscal_year_id)

    def _get_government_level(self, organization):
        """Central / Provincial / District from the organisation segment
        (nearest parent that has it)."""
        org = organization.sudo()
        while org:
            if org.x_seg_type_of_govt:
                return org.x_seg_type_of_govt
            org = org.parent_id
        return False

    def _get_year_labels(self):
        years = self._get_years()
        return [y.name if y else label for y, label in zip(years, ('FY', 'FY+1', 'FY+2'))]

    def _get_columns(self):
        fy, fy1, fy2 = self._get_year_labels()
        return [
            (_('No'), 'no', 'no'),
            (_('Project Code'), 'code', 'text'),
            (_('Program / Project'), 'name', 'text'),
            (_('Organization'), 'organization', 'text'),
            (_('Funding Source'), 'funding', 'text'),
            (_('Status'), 'status', 'text'),
            (_('Total Cost Estimate'), 'cost_estimate', 'amount'),
            (_('Proposed %s') % fy, 'fy', 'amount'),
            (_('Proposed %s') % fy1, 'fy1', 'amount'),
            (_('Proposed %s') % fy2, 'fy2', 'amount'),
        ]

    def _project_row(self, project):
        years = self._get_years()
        amounts = []
        for year in years:
            amounts.append(sum(project.year_breakdown_ids.filtered(
                lambda l: year and l.fiscal_year_id == year).mapped('amount')))
        program = project.program_id.display_name if project.is_part_of_program else ''
        return {
            'code': project.project_code or '',
            'name': ('%s / %s' % (program, project.name)) if program else (project.name or ''),
            'organization': project.department_id.display_name or '',
            'funding': project.funding_agency_id.display_name or ', '.join(
                project.funding_ratio_ids.mapped('funding_agency_id.display_name')),
            'status': self._selection_label(project, 'state'),
            'cost_estimate': project.cost_estimate_total,
            'fy': amounts[0],
            'fy1': amounts[1],
            'fy2': amounts[2],
        }

    def _make_section(self, title, projects):
        rows = []
        for no, project in enumerate(projects, start=1):
            row = self._project_row(project)
            row['no'] = no
            rows.append(row)
        return {
            'title': title,
            'rows': rows,
            'totals': self._sum_totals(rows, ('cost_estimate', 'fy', 'fy1', 'fy2')),
        }
