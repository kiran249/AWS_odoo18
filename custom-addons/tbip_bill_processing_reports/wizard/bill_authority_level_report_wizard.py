from collections import OrderedDict

from odoo import models, fields, _

# Approval levels, in processing order. The level of a step is read from
# its name (tier definitions are named per organization, e.g.
# "Treasury Head - MOF").
LEVELS = ['HOD', 'Ordonator', 'Treasury Inspection Officer',
          'Treasury Inspection Head', 'Treasury Officer', 'Treasury Head', 'Other']


class BillAuthorityLevelReportWizard(models.TransientModel):
    """T4550: bills processed at each approval level (HOD, Ordonator,
    Treasury Inspection Officer / Head, Treasury Head...), and by approver."""
    _name = 'bill.authority.level.report.wizard'
    _inherit = ['bill.processing.report.base']
    _description = 'Bills by Authority Level Report Wizard'

    _report_title = 'Bills by Authority Level'
    _report_content_field = 'authority_level_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_authority_level'
    _report_filename = 'Bills_by_Authority_Level'

    show_approvers = fields.Boolean(string='Details by Approver', default=True)

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.authority.level.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.authority_level_content}}
    authority_level_content = fields.Char(string='Authority Level Table')

    _keys = ('approved', 'rejected', 'returned', 'hold', 'pending', 'processed')

    def _get_level(self, review):
        name = (review.definition_id.name or review.name or '').lower()
        if 'inspection' in name:
            return 'Treasury Inspection Head' if 'head' in name else 'Treasury Inspection Officer'
        if 'treasury' in name:
            return 'Treasury Head' if 'head' in name else 'Treasury Officer'
        if 'ordonator' in name or 'ordinator' in name:
            return 'Ordonator'
        if 'hod' in name or 'head of department' in name:
            return 'HOD'
        return 'Other'

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Authority Level'), 'level', 'text'),
            (_('Bills Processed'), 'processed', 'int'),
            (_('Approved'), 'approved', 'int'),
            (_('Rejected'), 'rejected', 'int'),
            (_('Returned'), 'returned', 'int'),
            (_('On Hold'), 'hold', 'int'),
            (_('Pending'), 'pending', 'int'),
            (_('Approved Amount'), 'amount', 'amount'),
        ]

    def _get_approver_columns(self):
        columns = self._get_columns()
        columns.insert(2, (_('Approver'), 'approver', 'text'))
        return columns

    def _new_row(self, **values):
        row = dict.fromkeys(self._keys, 0)
        row['amount'] = 0.0
        row.update(values)
        return row

    def _get_sections(self):
        self.ensure_one()
        bills = self._get_bills()
        reviews = self._get_reviews(bills)
        by_level = OrderedDict((level, self._new_row(level=_(level))) for level in LEVELS)
        by_approver = {}
        for bill in bills:
            amount = self._bill_amount(bill)
            for review in reviews.get(bill.id, []):
                status = review.status
                if status not in self._keys:
                    continue  # waiting: the step is not reached yet
                level = self._get_level(review)
                if status == 'pending':
                    approver = ', '.join(review.reviewer_ids.mapped('name'))
                elif status == 'hold':
                    approver = review.hold_by_user_id.name or review.done_by.name or ''
                else:
                    approver = review.done_by.name or ''
                rows = [by_level[level],
                        by_approver.setdefault((LEVELS.index(level), approver), self._new_row(
                            level=_(level), approver=approver))]
                for row in rows:
                    row[status] += 1
                    if status != 'pending':
                        row['processed'] += 1
                    if status == 'approved':
                        row['amount'] += amount
        levels = self._number_rows([r for r in by_level.values()
                                    if any(r[k] for k in self._keys)])
        sections = [{'title': _('Bills by Authority Level'), 'rows': levels,
                     'totals': self._sum_totals(levels, self._keys + ('amount',))}]
        if self.show_approvers:
            approvers = self._number_rows([by_approver[k] for k in sorted(by_approver)])
            sections.append({'title': _('Bills by Approver'), 'rows': approvers,
                             'columns': self._get_approver_columns(),
                             'totals': self._sum_totals(approvers, self._keys + ('amount',))})
        return sections
