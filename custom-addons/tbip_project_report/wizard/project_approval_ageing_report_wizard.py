from odoo import api, models, fields, _
from odoo.exceptions import ValidationError

# Fields read on the approved record, first one found is used.
ORGANIZATION_FIELDS = ('department_id', 'segment1')
AMOUNT_FIELDS = ('cost_estimate_total', 'amount_total', 'amount')


class ProjectApprovalAgeingReportWizard(models.TransientModel):
    """Outstanding approvals with how long each has been waiting.

    Reads the pending tier reviews (the step waiting on an approver now).
    Projects by default; other documents of the project cycle (procurement
    plan, PO / contract, bills...) can be added in Document Types."""
    _name = 'project.approval.ageing.report.wizard'
    _inherit = ['project.report.mixin']
    _description = 'Outstanding Approvals Ageing Report Wizard'

    _report_title = 'Outstanding Approvals Ageing'
    _report_content_field = 'approval_ageing_content'
    _report_action = 'tbip_project_report.action_report_project_approval_ageing'
    _report_filename = 'Outstanding_Approvals_Ageing'

    model_ids = fields.Many2many(
        'ir.model', 'project_ageing_report_model_rel', 'wizard_id', 'res_id', string='Document Types',
        domain="[('id', 'in', available_model_ids)]",
        default=lambda self: self.env['ir.model']._get('project.project'),
        help="Documents whose pending approvals are listed. Leave empty for all.")
    available_model_ids = fields.Many2many(
        'ir.model', compute='_compute_available_model_ids')
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Sub units are included.")
    reviewer_id = fields.Many2one('res.users', string='Pending With')
    as_of_date = fields.Date(
        string='As of Date', required=True, default=fields.Date.context_today)
    ageing_ranges = fields.Char(
        string='Ageing Ranges (days)', required=True, default='7,15,30,60,90',
        help="Upper limit of each range, comma separated. "
             "7,15,30,60,90 gives 0-7, 8-15, 16-30, 31-60, 61-90 and over 90 days.")
    min_days = fields.Integer(string='Pending at least (days)')

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'project.approval.ageing.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.approval_ageing_content}}
    approval_ageing_content = fields.Char(string='Approvals Ageing Table')
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_label')

    _filter_fields = ['model_ids', 'department_id', 'reviewer_id', 'as_of_date', 'min_days']

    def _compute_available_model_ids(self):
        # Document types that go through tier validation.
        names = [model for model, in self.env['tier.review'].sudo()._read_group([], ['model'])]
        models_ = self.env['ir.model'].search([('model', 'in', names)])
        for rec in self:
            rec.available_model_ids = models_

    @api.depends(*_filter_fields)
    def _compute_filter_label(self):
        for rec in self:
            rec.filter_label = rec._build_filter_label(rec._filter_fields)

    @api.constrains('ageing_ranges')
    def _check_ageing_ranges(self):
        for rec in self:
            rec._get_limits()

    def _get_limits(self):
        try:
            limits = [int(x) for x in (self.ageing_ranges or '').split(',') if x.strip()]
        except ValueError:
            raise ValidationError(_("Ageing Ranges must be whole numbers separated by commas, e.g. 7,15,30,60,90."))
        if not limits or limits != sorted(set(limits)) or limits[0] < 0:
            raise ValidationError(_("Ageing Ranges must be increasing numbers, e.g. 7,15,30,60,90."))
        return limits

    def _get_buckets(self):
        """[(label, low, high)], high None for the last open range."""
        buckets, low = [], 0
        for limit in self._get_limits():
            buckets.append((_('%s-%s days') % (low, limit), low, limit))
            low = limit + 1
        buckets.append((_('Over %s days') % (low - 1), low, None))
        return buckets

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_reviews(self):
        domain = [('status', '=', 'pending')]
        if self.model_ids:
            domain.append(('model', 'in', self.model_ids.mapped('model')))
        if self.reviewer_id:
            domain.append(('reviewer_ids', 'in', self.reviewer_id.ids))
        return self.env['tier.review'].sudo().search(domain, order='create_date')

    def _record_value(self, record, fnames):
        for fname in fnames:
            if fname in record._fields:
                return record[fname]
        return False

    def _get_rows(self):
        org_ids = None
        if self.department_id:
            org_ids = set(self.env['account.analytic.account'].search(
                [('id', 'child_of', self.department_id.id)]).ids)
        reviews = self._get_reviews()
        model_names = dict(
            (m.model, m.name) for m in self.env['ir.model'].search(
                [('model', 'in', list(set(reviews.mapped('model'))))]))
        buckets = self._get_buckets()
        rows = []
        for review in reviews:
            if review.model not in self.env:
                continue
            # Only documents the user can open are listed.
            record = self.env[review.model].browse(review.res_id).exists()
            if not record or not record.has_access('read'):
                continue
            organization = self._record_value(record, ORGANIZATION_FIELDS)
            if org_ids is not None and (not organization or organization.id not in org_ids):
                continue
            since = review.assigned_datetime or review.create_date
            days = (self.as_of_date - fields.Datetime.context_timestamp(self, since).date()).days
            if days < (self.min_days or 0):
                continue
            bucket = next(label for label, low, high in buckets if high is None or days <= high)
            reviewers = review.reviewer_ids if 'reviewer_ids' in review._fields else review.reviewer_id
            amount = self._record_value(record, AMOUNT_FIELDS)
            rows.append({
                'document_type': model_names.get(review.model, review.model),
                'reference': record.display_name or '',
                'organization': organization.display_name if organization else '',
                'step': review.definition_id.name or review.name or '',
                'pending_with': ', '.join(reviewers.mapped('name')),
                'requested_by': review.requested_by.name or '',
                'requested_on': fields.Datetime.context_timestamp(self, since).date(),
                'days': days,
                'bucket': bucket,
                'amount': amount if isinstance(amount, (int, float)) else 0.0,
            })
        rows.sort(key=lambda r: -r['days'])
        for no, row in enumerate(rows, start=1):
            row['no'] = no
        return rows

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Document Type'), 'document_type', 'text'),
            (_('Reference'), 'reference', 'text'),
            (_('Organization'), 'organization', 'text'),
            (_('Approval Step'), 'step', 'text'),
            (_('Pending With'), 'pending_with', 'text'),
            (_('Requested By'), 'requested_by', 'text'),
            (_('Pending Since'), 'requested_on', 'date'),
            (_('Days Pending'), 'days', 'int'),
            (_('Ageing'), 'bucket', 'text'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _get_summary_columns(self):
        return [
            (_('Ageing'), 'bucket', 'text'),
            (_('Number of Documents'), 'count', 'int'),
            (_('% of Documents'), 'share', 'percent'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _get_sections(self):
        self.ensure_one()
        rows = self._get_rows()
        summary = []
        for label, _low, _high in self._get_buckets():
            in_bucket = [r for r in rows if r['bucket'] == label]
            summary.append({
                'bucket': label,
                'count': len(in_bucket),
                'share': self._percent(len(in_bucket), len(rows)),
                'amount': sum(r['amount'] for r in in_bucket),
            })
        return [
            {'title': _('Ageing Profile'), 'rows': summary if rows else [],
             'columns': self._get_summary_columns(),
             'totals': {'count': len(rows), 'share': 100.0 if rows else 0.0,
                        'amount': sum(r['amount'] for r in rows)}},
            {'title': _('Outstanding Approvals'), 'rows': rows,
             'totals': {'amount': sum(r['amount'] for r in rows)}},
        ]
