from collections import OrderedDict

from odoo import models, fields, _

# Columns of the summary: status of the bill today.
SUMMARY_STATUSES = OrderedDict([
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
    ('pending', 'Pending'),
    ('hold', 'On Hold'),
    ('draft', 'Draft'),
])

GROUP_BY = [
    ('bill_type', 'Bill Type'),
    ('sector', 'Sector'),
    ('account', 'Account Head'),
    ('funding_agency', 'Funding Agency'),
    ('project', 'Project'),
    ('organization', 'Organization'),
    ('treasury', 'Treasury'),
    ('vendor', 'Vendor / Payee'),
]


class BillSummaryReportWizard(models.TransientModel):
    """Bills created, approved, rejected, pending and on hold, number and
    amount, grouped by one dimension for the period.
    T4607 category wise (bill type, advance category for advance bills),
    T4603 by sector, T4602 by account head (line amounts), T4604 by funding
    agency / project, T4630 any combination of the filters."""
    _name = 'bill.summary.report.wizard'
    _inherit = ['bill.processing.report.base']
    _description = 'Bill Summary Report Wizard'

    _report_title = 'Bill Summary'
    _report_content_field = 'bill_summary_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_summary'
    _report_filename = 'Bill_Summary'

    group_by = fields.Selection(GROUP_BY, string='Group By', required=True, default='bill_type')
    partner_id = fields.Many2one('res.partner', string='Vendor / Payee')
    bill_claim_type_id = fields.Many2one('bill.claim.type', string='Claim Type')

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.summary.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.bill_summary_content}}
    bill_summary_content = fields.Char(string='Bill Summary Table')

    _filter_fields = ['date_from', 'date_to', 'group_by', 'treasury_type', 'department_id',
                      'bill_type_id', 'partner_id', 'bill_claim_type_id']

    def _get_bill_domain(self):
        domain = super()._get_bill_domain()
        if self.partner_id:
            domain.append(('partner_id', '=', self.partner_id.id))
        if self.bill_claim_type_id:
            domain.append(('bill_claim_type', '=', self.bill_claim_type_id.id))
        return domain

    def _summary_status(self, bill):
        status = self._bill_status(bill)
        if not status and bill.state == 'draft':
            return 'draft'
        return status

    # ------------------------------------------------------------------
    # Grouping
    # ------------------------------------------------------------------
    @staticmethod
    def _related_name(record, fname):
        if fname not in record._fields:
            return ''
        return record[fname].display_name or ''

    def _group_amounts(self, bill):
        """[(group label, amount)] of the bill. Account Head splits the bill
        on its lines; the other groupings take the bill total."""
        if self.group_by == 'account':
            result = OrderedDict()
            for line in bill.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
                label = line.account_id.display_name or ''
                result[label] = result.get(label, 0.0) + abs(line.balance)
            return list(result.items()) or [('', self._bill_amount(bill))]
        if self.group_by == 'bill_type':
            label = bill.bill_type_id.display_name or ''
            category = self._related_name(bill, 'advance_category_id')
            if category:
                label = '%s / %s' % (label, category)
        elif self.group_by == 'sector':
            label = self._related_name(bill.segment1, 'sector_id')
        elif self.group_by == 'funding_agency':
            label = self._related_name(bill, 'fund_agency_type_id')
        elif self.group_by == 'project':
            label = self._related_name(bill, 'project_id')
        elif self.group_by == 'organization':
            label = bill.segment1.display_name or ''
        elif self.group_by == 'treasury':
            label = self._selection_label(bill, 'treasury_type')
        else:
            label = bill.partner_id.display_name or ''
        return [(label, self._bill_amount(bill))]

    # ------------------------------------------------------------------
    # Sections
    # ------------------------------------------------------------------
    def _group_label(self):
        return dict(GROUP_BY).get(self.group_by, '')

    def _count_keys(self):
        return ('total',) + tuple(SUMMARY_STATUSES)

    def _amount_keys(self):
        return tuple('%s_amount' % k for k in self._count_keys())

    def _get_columns(self):
        return [(_('No'), 'no', 'no'), (_(self._group_label()), 'group', 'text'),
                (_('Total Bills'), 'total', 'int')] + [
            (_(label), key, 'int') for key, label in SUMMARY_STATUSES.items()]

    def _get_amount_columns(self):
        return [(_('No'), 'no', 'no'), (_(self._group_label()), 'group', 'text'),
                (_('Total Amount'), 'total_amount', 'amount')] + [
            (_('%s Amount') % _(label), '%s_amount' % key, 'amount')
            for key, label in SUMMARY_STATUSES.items()]

    def _empty_row(self, label):
        return dict({k: 0 for k in self._count_keys() + self._amount_keys()}, group=label)

    def _get_sections(self):
        self.ensure_one()
        not_set = _('Not Set')
        groups = OrderedDict()
        totals = self._empty_row(_('Total'))
        for bill in self._get_bills():
            status = self._summary_status(bill)
            if not status:
                continue
            # Totals count each bill once, also when it is split on accounts.
            totals['total'] += 1
            totals[status] += 1
            amount = self._bill_amount(bill)
            totals['total_amount'] += amount
            totals['%s_amount' % status] += amount
            for label, part in self._group_amounts(bill):
                row = groups.setdefault(label or not_set, self._empty_row(label or not_set))
                row['total'] += 1
                row[status] += 1
                row['total_amount'] += part
                row['%s_amount' % status] += part
        rows = sorted(groups.values(), key=lambda r: (r['group'] == not_set, r['group']))
        rows = self._number_rows(rows)
        # Account Head: line amounts, a bill with several accounts is
        # counted under each of them (not twice in the totals).
        return [
            {'title': _('Number of Bills'), 'rows': rows, 'totals': totals},
            {'title': _('Amount of Bills'), 'rows': rows, 'totals': totals,
             'columns': self._get_amount_columns()},
        ]
