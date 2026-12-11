from collections import OrderedDict

from odoo import models, fields, _


class BillAuditTrailReportWizard(models.TransientModel):
    """T4689: audit trail of journal entries (vendor bills, manual journal
    entries, refunds): each request, approval level, rejection, return, hold
    and the posting, with who, when and comment."""
    _name = 'bill.audit.trail.report.wizard'
    _inherit = ['bill.processing.report.base']
    _description = 'Journal Entry Audit Trail Report Wizard'

    _report_title = 'Journal Entry Audit Trail'
    _report_content_field = 'audit_trail_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_audit_trail'
    _report_filename = 'Journal_Entry_Audit_Trail'

    document_type = fields.Selection([
        ('all', 'All'),
        ('in_invoice', 'Vendor Bills'),
        ('entry', 'Journal Entries'),
    ], string='Document Type', required=True, default='all',
        help="All: vendor bills, journal entries, refunds and debit notes. Journal "
             "entries without an organization or treasury are left out when those "
             "filters are set.")
    action = fields.Selection(
        selection=lambda self: self._action_selection(), string='Action',
        help="Leave empty for all actions.")
    user_id = fields.Many2one('res.users', string='Done By', help="Leave empty for all users.")

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.audit.trail.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.audit_trail_content}}
    audit_trail_content = fields.Char(string='Audit Trail Table')

    _filter_fields = ['date_from', 'date_to', 'document_type', 'action', 'user_id', 'treasury_type',
                      'department_id', 'bill_type_id']

    def _get_bill_domain(self):
        domain = [d for d in super()._get_bill_domain() if d != ('move_type', '=', 'in_invoice')]
        if self.document_type == 'all':
            types = ['in_invoice', 'in_refund', 'out_invoice', 'out_refund', 'entry']
        else:
            types = [self.document_type]
        return [('move_type', 'in', types)] + domain

    def _action_selection(self):
        history = self.env['history.move']._fields['status']._description_selection(self.env)
        return [('requested', _('Requested for Approval'))] + list(history) + [('posted', _('Posted'))]

    def _action_label(self, key):
        return dict(self._action_selection()).get(key, key or '')

    def _local_datetime(self, value):
        if not value:
            return ''
        return fields.Datetime.context_timestamp(self, value).strftime('%d/%m/%Y %H:%M')

    def _posting_events(self, bills):
        """[(bill, user name, datetime)] of the change to Posted, from the chatter."""
        if not bills:
            return []
        posted = dict(self.env['account.move']._fields['state']._description_selection(self.env)).get('posted')
        values = self.env['mail.tracking.value'].sudo().search([
            ('mail_message_id.model', '=', 'account.move'),
            ('mail_message_id.res_id', 'in', bills.ids),
            ('field_id.name', '=', 'state'),
            ('new_value_char', '=', posted),
        ])
        by_id = {b.id: b for b in bills}
        return [(by_id[v.mail_message_id.res_id], v.mail_message_id.author_id.name or '',
                 v.mail_message_id.date) for v in values if v.mail_message_id.res_id in by_id]

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Document No.'), 'bill_no', 'text'),
            (_('Document Type'), 'document', 'text'),
            (_('Date'), 'bill_date', 'date'),
            (_('Organization'), 'organization', 'text'),
            (_('Level / Step'), 'step', 'text'),
            (_('Action'), 'action', 'text'),
            (_('Done By'), 'done_by', 'text'),
            (_('Assigned To'), 'todo_by', 'text'),
            (_('Date / Time'), 'when', 'text'),
            (_('Comment'), 'comment', 'text'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _get_sections(self):
        self.ensure_one()
        bills = self._get_bills()
        events = []
        for history in self.env['history.move'].sudo().search([('move_id', 'in', bills.ids)]):
            key = history.status or 'requested'
            events.append((history.move_id, key, history.description or '', history.done_by,
                           history.todo_by.name or '', history.validation_date,
                           (history.comment or '').strip()))
        for bill, user, when in self._posting_events(bills):
            events.append((bill, 'posted', '', user, '', when, ''))
        if self.action:
            events = [e for e in events if e[1] == self.action]
        if self.user_id:
            events = [e for e in events if (e[3].id if hasattr(e[3], 'id') else False) == self.user_id.id
                      or e[3] == self.user_id.name]
        events.sort(key=lambda e: (e[0].invoice_date or e[0].date, e[0].id,
                                   e[5] or fields.Datetime.now()))
        rows, counts = [], OrderedDict()
        for bill, key, step, user, todo, when, comment in events:
            row = self._bill_row(bill)
            label = self._action_label(key)
            row.update({
                'document': self._selection_label(bill, 'move_type'),
                'step': step,
                'action': label,
                'done_by': user.name if hasattr(user, 'name') else (user or ''),
                'todo_by': todo,
                'when': self._local_datetime(when),
                'comment': comment,
            })
            rows.append(row)
            counts[label] = counts.get(label, 0) + 1
        summary = [{'action': k, 'count': v} for k, v in counts.items()]
        return [
            {'title': _('Summary by Action'), 'rows': summary,
             'columns': [(_('Action'), 'action', 'text'), (_('Number of Actions'), 'count', 'int')],
             'totals': self._sum_totals(summary, ('count',))},
            {'title': _('Audit Trail'), 'rows': self._number_rows(rows)},
        ]
