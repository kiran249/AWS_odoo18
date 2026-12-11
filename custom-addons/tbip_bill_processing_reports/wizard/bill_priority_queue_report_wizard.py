from collections import OrderedDict

from odoo import models, fields, _


class BillPriorityQueueReportWizard(models.TransientModel):
    """T4621: pending bills in their processing queue, per treasury.

    - Seniority queue: bills in order of arrival (bill date, then entry).
    - Priority queue: bills in order of their bill type's priority (lowest
      number first), then bill date. The priority of a bill is the priority
      of its bill type (Accounting > Configuration > Bill Types).
    - A bill is pushed from the seniority queue to the priority queue when
      its position in the priority queue is ahead of its seniority position."""
    _name = 'bill.priority.queue.report.wizard'
    _inherit = ['bill.processing.report.base']
    _description = 'Priority Queue Bills Report Wizard'

    _report_title = 'Priority Queue Bills'
    _report_content_field = 'priority_queue_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_priority_queue'
    _report_filename = 'Priority_Queue_Bills'

    # The queue holds bills of any age still waiting: default to the whole year.
    date_from = fields.Date(
        default=lambda self: fields.Date.context_today(self).replace(month=1, day=1))

    only_pushed = fields.Boolean(
        string='Only Bills Pushed Ahead',
        help="Only the bills moved ahead of older bills by their bill type priority.")

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.priority.queue.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.priority_queue_content}}
    priority_queue_content = fields.Char(string='Priority Queue Table')

    _filter_fields = ['date_from', 'date_to', 'only_pushed', 'treasury_type',
                      'department_id', 'bill_type_id']

    def _priority(self, bill):
        bill_type = bill.bill_type_id
        return bill_type.priority if bill_type and 'priority' in bill_type._fields else 0

    def _seniority_key(self, bill):
        return (bill.invoice_date or bill.date, bill.create_date or fields.Datetime.now(), bill.id)

    def _priority_key(self, bill):
        return (self._priority(bill) or 0,) + self._seniority_key(bill)

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Treasury'), 'treasury', 'text'),
            (_('Priority Position'), 'priority_pos', 'int'),
            (_('Seniority Position'), 'seniority_pos', 'int'),
            (_('Moved Up By'), 'moved', 'int'),
            (_('Bill No.'), 'bill_no', 'text'),
            (_('Bill Date'), 'bill_date', 'date'),
            (_('Bill Type'), 'bill_type', 'text'),
            (_('Bill Type Priority'), 'priority', 'int'),
            (_('Organization'), 'organization', 'text'),
            (_('Pending At Step'), 'step', 'text'),
            (_('Days Waiting'), 'days', 'int'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _get_summary_columns(self):
        return [
            (_('Bill Type Priority'), 'priority', 'int'),
            (_('Bill Type'), 'bill_type', 'text'),
            (_('Number of Bills'), 'count', 'int'),
            (_('Pushed Ahead'), 'pushed', 'int'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _get_sections(self):
        self.ensure_one()
        bills = self._bills_with_status(('pending',))
        reviews = self._get_reviews(bills)
        queues = OrderedDict()
        for bill in bills:
            queues.setdefault(self._selection_label(bill, 'treasury_type') or _('Not Set'),
                              self.env['account.move'])
            queues[self._selection_label(bill, 'treasury_type') or _('Not Set')] |= bill
        rows = []
        for treasury, queue in queues.items():
            seniority = {b.id: pos for pos, b in enumerate(queue.sorted(self._seniority_key), start=1)}
            for pos, bill in enumerate(queue.sorted(self._priority_key), start=1):
                moved = seniority[bill.id] - pos
                if self.only_pushed and moved <= 0:
                    continue
                review = reviews.get(bill.id, self.env['tier.review']).filtered(
                    lambda r: r.status == 'pending')[:1]
                since = review.assigned_datetime or review.create_date or bill.create_date
                row = self._bill_row(bill)
                row.update({
                    'treasury': treasury,
                    'priority_pos': pos,
                    'seniority_pos': seniority[bill.id],
                    'moved': moved if moved > 0 else '',
                    'priority': self._priority(bill),
                    'step': review.definition_id.name or review.name or '',
                    'days': self._days_since(since),
                })
                rows.append(row)
        groups = OrderedDict()
        for row in sorted(rows, key=lambda r: (r['priority'] or 0, r['bill_type'])):
            key = (row['priority'], row['bill_type'])
            group = groups.setdefault(key, {'priority': row['priority'], 'bill_type': row['bill_type'],
                                            'count': 0, 'pushed': 0, 'amount': 0.0})
            group['count'] += 1
            group['pushed'] += 1 if row['moved'] else 0
            group['amount'] += row['amount']
        summary = list(groups.values())
        return [
            {'title': _('Summary by Priority'), 'rows': summary,
             'columns': self._get_summary_columns(),
             'totals': self._sum_totals(summary, ('count', 'pushed', 'amount'))},
            {'title': _('Queue'), 'rows': self._number_rows(rows),
             'totals': self._sum_totals(rows, ('amount',))},
        ]
