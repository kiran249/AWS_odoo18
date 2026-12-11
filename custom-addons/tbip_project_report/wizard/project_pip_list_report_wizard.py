from odoo import models, fields, _


class ProjectPipListReportWizard(models.TransientModel):
    """Lists of public investment programs and projects from the budget
    proposals on the projects, in three parts:

    1. General public investment programs and projects: all of them.
    2. 1st category projects: projects whose Project Size is one of the
       1st Category Sizes (by default the largest size).
    3. Government priority investment programs: projects with the
       selected Priority (by default High)."""
    _name = 'project.pip.list.report.wizard'
    _inherit = ['project.investment.report.base']
    _description = 'Public Investment Programs List Wizard'

    _report_title = 'Public Investment Programs and Projects'
    _report_content_field = 'pip_list_content'
    _report_action = 'tbip_project_report.action_report_project_pip_list'
    _report_filename = 'Public_Investment_Programs'

    show_general = fields.Boolean(string='General Programs and Projects', default=True)
    show_first_category = fields.Boolean(string='1st Category Projects', default=True)
    show_priority = fields.Boolean(string="Government's Priority Programs", default=True)
    first_category_size_ids = fields.Many2many(
        'project.size', 'project_pip_report_size_rel', 'wizard_id', 'res_id', string='1st Category Sizes',
        default=lambda self: self.env['project.size'].search([], order='min_amount desc', limit=1),
        help="Project sizes counted as 1st category projects.")
    priority_classification = fields.Selection([
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low'),
    ], string='Priority Programs', default='high', required=True,
        help="Priority counted as Government's priority programs.")

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'project.pip.list.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.pip_list_content}}
    pip_list_content = fields.Char(string='Public Investment Programs Table')

    _filter_fields = ['fiscal_year_id', 'department_id', 'include_draft']

    def _get_columns(self):
        columns = super()._get_columns()
        # Size and priority next to the status, they decide parts 2 and 3.
        at = next(i for i, c in enumerate(columns) if c[1] == 'status')
        columns[at:at] = [(_('Size'), 'size', 'text'), (_('Priority'), 'priority', 'text')]
        return columns

    def _get_project_size(self, project):
        """Size from the cost estimate and the Project Size ranges. The
        stored size on older projects may be empty or out of date."""
        total = project.cost_estimate_total or 0.0
        for size in self.env['project.size'].search([], order='min_amount'):
            if total >= size.min_amount and (not size.max_amount or total < size.max_amount):
                return size
        return self.env['project.size']

    def _project_row(self, project):
        row = super()._project_row(project)
        row['size'] = self._get_project_size(project).name or ''
        row['priority'] = self._selection_label(project, 'priority_classification')
        return row

    def _get_sections(self):
        self.ensure_one()
        projects = self._get_projects()
        sections = []
        if self.show_general:
            sections.append(self._make_section(
                _('1. General Public Investment Programs and Projects'), projects))
        if self.show_first_category:
            sizes = self.first_category_size_ids
            sections.append(self._make_section(
                _('2. 1st Category Public Investment Projects'),
                projects.filtered(lambda p: self._get_project_size(p) in sizes)))
        if self.show_priority:
            sections.append(self._make_section(
                _("3. Government's Priority Investment Programs"),
                projects.filtered(
                    lambda p: p.priority_classification == self.priority_classification)))
        return sections
