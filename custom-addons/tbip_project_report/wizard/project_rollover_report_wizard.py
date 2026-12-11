from odoo import api, models, fields, _
from odoo.exceptions import ValidationError
from odoo.osv import expression


class ProjectRolloverReportWizard(models.TransientModel):
    """Rollover projects: approved projects started before the selected
    fiscal year and still running in it. For each one, what is done so far
    in the year and what is likely to be done by the end of the year.

    - Financial progress: posted bills against the year plan (Year-Wise
      Cost Breakdown). The year-end forecast keeps the pace so far.
    - Physical progress: reached milestones against all milestones."""
    _name = 'project.rollover.report.wizard'
    _inherit = ['project.report.mixin']
    _description = 'Rollover Projects Report Wizard'

    _report_title = 'Rollover Projects Details'
    _report_content_field = 'rollover_content'
    _report_action = 'tbip_project_report.action_report_project_rollover'
    _report_filename = 'Rollover_Projects'

    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string='Fiscal Year', required=True,
        default=lambda self: self.env['account.fiscal.year'].search(
            [('date_from', '<=', fields.Date.today()),
             ('date_to', '>=', fields.Date.today())], limit=1))
    as_of_date = fields.Date(
        string='Progress as of', required=True, default=fields.Date.context_today,
        help="Progress is counted up to this date; the rest of the year is forecast.")
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Sub units are included.")
    implementing_agency_id = fields.Many2one(
        'account.analytic.account', string='Implementing Agency',
        domain="[('plan_id.segments', '=', 'segment1')]")
    multi_year_only = fields.Boolean(string='Multi-Year Projects Only')

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'project.rollover.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.rollover_content}}
    rollover_content = fields.Char(string='Rollover Projects Table')
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_label')

    _filter_fields = ['fiscal_year_id', 'as_of_date', 'department_id',
                      'implementing_agency_id', 'multi_year_only']

    @api.depends(*_filter_fields)
    def _compute_filter_label(self):
        for rec in self:
            rec.filter_label = rec._build_filter_label(rec._filter_fields)

    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id(self):
        """Keep the as of date inside the chosen year: today for the current
        year, the year end for a past year, the year start for a future one."""
        fy = self.fiscal_year_id
        if fy and self.as_of_date and not (fy.date_from <= self.as_of_date <= fy.date_to):
            today = fields.Date.context_today(self)
            self.as_of_date = min(max(today, fy.date_from), fy.date_to)

    @api.constrains('fiscal_year_id', 'as_of_date')
    def _check_as_of_date(self):
        for rec in self:
            fy = rec.fiscal_year_id
            if fy and rec.as_of_date and not (fy.date_from <= rec.as_of_date <= fy.date_to):
                raise ValidationError(_("Progress as of must be inside the selected fiscal year."))

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_projects(self):
        start = self.fiscal_year_id.date_from
        domain = [
            ('state', '=', 'approved'),
            # Started before the year (approved earlier but starting in the
            # year is a new project, not a rollover)...
            '|',
            ('opening_date', '<', start),
            ('year_breakdown_ids.fiscal_year_id.date_to', '<', start),
            # ... and not closed before it.
            '|', ('closing_date', '=', False), ('closing_date', '>=', start),
        ]
        if self.multi_year_only:
            domain.append(('type_of_project', '=', 'multi_year'))
        if self.department_id:
            domain.append(('department_id', 'child_of', self.department_id.id))
        if self.implementing_agency_id:
            domain.append(('implementing_agency_id', '=', self.implementing_agency_id.id))
        return self.env['project.project'].search(
            expression.normalize_domain(domain), order='project_code, name')

    def _get_bill_amounts(self, project):
        """(spent before the year, spent in the year up to the as of date)."""
        fy = self.fiscal_year_id
        # Only totals are printed; bills may belong to restricted entries.
        bills = project.sudo()._get_project_bill_lines(states=['posted']).mapped('move_id')
        before = sum(b.amount_total for b in bills
                     if b.invoice_date and b.invoice_date < fy.date_from)
        in_year = sum(b.amount_total for b in bills
                      if b.invoice_date and fy.date_from <= b.invoice_date <= self.as_of_date)
        return before, in_year

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Project Code'), 'code', 'text'),
            (_('Project'), 'name', 'text'),
            (_('Organization'), 'organization', 'text'),
            (_('Start'), 'start', 'date'),
            (_('End'), 'end', 'date'),
            (_('Total Cost Estimate'), 'cost_estimate', 'amount'),
            (_('Spent Previous Years'), 'spent_before', 'amount'),
            (_('Planned (Year)'), 'planned', 'amount'),
            (_('Actual to Date'), 'actual', 'amount'),
            (_('% Completed'), 'completed', 'percent'),
            (_('Remaining (Year)'), 'remaining', 'amount'),
            (_('Forecast Year-End'), 'forecast', 'amount'),
            (_('% Likely by Year-End'), 'forecast_pct', 'percent'),
            (_('Milestones Reached'), 'milestones', 'text'),
            (_('% Physical Progress'), 'physical', 'percent'),
        ]

    def _get_sections(self):
        self.ensure_one()
        fy = self.fiscal_year_id
        year_days = (fy.date_to - fy.date_from).days + 1
        elapsed = ((self.as_of_date - fy.date_from).days + 1) / year_days
        rows = []
        for no, p in enumerate(self._get_projects(), start=1):
            planned = sum(p.year_breakdown_ids.filtered(
                lambda l: l.fiscal_year_id == fy).mapped('amount'))
            before, actual = self._get_bill_amounts(p)
            # Same pace for the rest of the year, never above the year plan
            # once the plan is reached.
            forecast = actual / elapsed if elapsed else actual
            if planned and actual <= planned:
                forecast = min(forecast, planned)
            milestones = p.milestone_ids if 'milestone_ids' in p._fields else self.env['project.milestone']
            reached = milestones.filtered('is_reached')
            rows.append({
                'no': no,
                'code': p.project_code or '',
                'name': p.name or '',
                'organization': p.department_id.display_name or '',
                'start': p.opening_date,
                'end': p.closing_date,
                'cost_estimate': p.cost_estimate_total,
                'spent_before': before,
                'planned': planned,
                'actual': actual,
                'completed': self._percent(actual, planned),
                'remaining': max(planned - actual, 0.0),
                'forecast': forecast,
                'forecast_pct': self._percent(forecast, planned),
                'milestones': '%s / %s' % (len(reached), len(milestones)) if milestones else '',
                'physical': self._percent(len(reached), len(milestones)),
            })
        totals = self._sum_totals(rows, (
            'cost_estimate', 'spent_before', 'planned', 'actual', 'remaining', 'forecast'))
        totals['completed'] = self._percent(totals['actual'], totals['planned'])
        totals['forecast_pct'] = self._percent(totals['forecast'], totals['planned'])
        return [{'title': None, 'rows': rows, 'totals': totals}]
