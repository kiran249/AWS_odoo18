from collections import OrderedDict

from odoo import models, fields, _
from odoo.tools import html2plaintext

# Status of the bill today, plus Returned (bills returned during approval).
BILL_STATUSES = OrderedDict([
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
    ('pending', 'Pending'),
    ('hold', 'On Hold'),
    ('returned', 'Returned'),
    ('cancelled', 'Cancelled'),
    ('draft', 'Draft (Not Submitted)'),
])


class BillStatusReportWizard(models.TransientModel):
    """Bills by status, period wise, organization wise and treasury wise.
    T08: T4598 approved, T4597 rejected, T4596 pending, T4622 on hold.
    T07: T4616 pending action, T4600 long pending, T4617 cancelled,
    T4618 returned, T4605 incomplete (draft, not submitted)."""
    _name = 'bill.status.report.wizard'
    _inherit = ['bill.period.report.base']
    _description = 'Bill Status Report Wizard'

    _report_title = 'Bill Status Report'
    _report_content_field = 'bills_by_status_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_status'
    _report_filename = 'Bill_Status_Report'

    status = fields.Selection(
        list(BILL_STATUSES.items()), string='Status',
        help="Leave empty for the current status of all bills (Returned is "
             "picked on its own: those bills are back in approval).")
    pending_days = fields.Integer(
        string='Pending More Than (Days)',
        help="Pending bills only: bills waiting at their step for more than this "
             "number of days. 0 for all pending bills.")
    group_by_bill_type = fields.Boolean(
        string='Summary by Bill Type', help="Add the bill type to the summary.")

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.status.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.bills_by_status_content}}
    bills_by_status_content = fields.Char(string='Bill Status Table')

    _filter_fields = ['date_from', 'date_to', 'status', 'pending_days', 'treasury_type',
                      'department_id', 'bill_type_id']

    # Step column labels per status: (step, by, on).
    _STEP_LABELS = {
        'approved': ('Final Approval Step', 'Final Approver', 'Approved On'),
        'rejected': ('Rejected At Step', 'Rejected By', 'Rejected On'),
        'pending': ('Pending At Step', 'Pending With', 'Pending Since'),
        'hold': ('On Hold At Step', 'Put on Hold By', 'On Hold Since'),
        'returned': ('Returned At Step', 'Returned By', 'Returned On'),
        'cancelled': ('Stage', 'Cancelled By', 'Cancelled On'),
        'draft': ('Stage', 'Created By', 'Created On'),
        False: ('Step', 'By', 'Date'),
    }

    def _summary_by_bill_type(self):
        return self.group_by_bill_type

    # ------------------------------------------------------------------
    # Bills
    # ------------------------------------------------------------------
    def _get_bill_domain(self):
        domain = super()._get_bill_domain()
        if self.status in (False, 'cancelled'):
            domain = [d for d in domain if d != ('state', '!=', 'cancel')]
        return domain

    def _current_status(self, bill):
        if bill.state == 'cancel':
            return 'cancelled'
        status = self._bill_status(bill)
        if not status and bill.state == 'draft':
            return 'draft'
        return status

    def _get_target_bills(self):
        bills = self._get_bills()
        if self.status == 'returned':
            return bills.filtered(lambda b: self._last_history(b, 'returned'))
        statuses = (self.status,) if self.status else tuple(k for k in BILL_STATUSES if k != 'returned')
        bills = bills.filtered(lambda b: self._current_status(b) in statuses)
        if self.status == 'pending' and self.pending_days > 0:
            reviews = self._get_reviews(bills)
            bills = bills.filtered(lambda b: self._days_since(
                self._pending_since(reviews.get(b.id, self.env['tier.review']))) > self.pending_days)
        return bills

    def _pending_since(self, reviews):
        review = reviews.filtered(lambda r: r.status == 'pending')[:1]
        return review.assigned_datetime or review.create_date

    def _cancel_info(self, bill):
        """(user, datetime) of the change to Cancelled, from the chatter."""
        value = self.env['mail.tracking.value'].sudo().search([
            ('mail_message_id.model', '=', 'account.move'),
            ('mail_message_id.res_id', '=', bill.id),
            ('field_id.name', '=', 'state'),
            ('new_value_char', '=', dict(bill._fields['state']._description_selection(self.env)).get('cancel')),
        ], order='id desc', limit=1)
        message = value.mail_message_id
        return message.author_id.name or '', message.date

    # ------------------------------------------------------------------
    # Columns and rows
    # ------------------------------------------------------------------
    def _get_columns(self):
        step, by, on = self._STEP_LABELS[self.status or False]
        columns = self._bill_columns()[:-1]
        if not self.status:
            columns.append((_('Status'), 'status', 'text'))
        columns += [(_(step), 'step', 'text'), (_(by), 'by', 'text')]
        if self.status == 'returned':
            columns.append((_('Returned To'), 'returned_to', 'text'))
        columns.append((_(on), 'on', 'date'))
        if self.status in (False, 'pending', 'hold', 'draft'):
            columns.append((_('Days'), 'days', 'int'))
        if self.status == 'pending':
            columns.append((_('Ordonator'), 'ordonator', 'text'))
        if self.status in (False, 'rejected', 'hold', 'returned'):
            columns.append((_('Reason / Comment'), 'comment', 'text'))
        columns.append((_('Amount'), 'amount', 'amount'))
        return columns

    def _extra_row(self, bill, reviews):
        status = 'returned' if self.status == 'returned' else self._current_status(bill)
        row = {'status': _(BILL_STATUSES.get(status, '')), 'step': '', 'by': '', 'on': False,
               'days': '', 'comment': '', 'returned_to': '', 'ordonator': ''}
        if status == 'approved':
            review = reviews.filtered(lambda r: r.status == 'approved').sorted(
                lambda r: (r.reviewed_date or fields.Datetime.now(), r.sequence))[-1:]
            history = self._last_history(bill, 'approved')
            row.update(step=review.definition_id.name or review.name or history.description or '',
                       by=review.done_by.name or history.done_by.name or '',
                       on=self._local_date(review.reviewed_date or history.validation_date))
        elif status == 'rejected':
            # The history is kept when the bill is set back to draft.
            history = self._last_history(bill, 'rejected')
            review = reviews.filtered(lambda r: r.status == 'rejected')[-1:]
            reason = history.comment or review.comment or html2plaintext(bill.rejected_message or '')
            row.update(step=history.description or review.definition_id.name or review.name or '',
                       by=history.done_by.name or review.done_by.name or '',
                       on=self._local_date(history.validation_date or review.reviewed_date),
                       comment=(reason or '').strip())
        elif status == 'pending':
            review = reviews.filtered(lambda r: r.status == 'pending')[:1]
            since = self._pending_since(reviews)
            ordonator = bill.segment1.ordinator_id if 'ordinator_id' in bill.segment1._fields else False
            row.update(step=review.definition_id.name or review.name or '',
                       by=', '.join(review.reviewer_ids.mapped('name')),
                       on=self._local_date(since), days=self._days_since(since),
                       ordonator=ordonator.name if ordonator else '')
        elif status == 'hold':
            review = reviews.filtered(lambda r: r.status == 'hold')[:1]
            since = review.write_date
            row.update(step=review.definition_id.name or review.name or '',
                       by=review.hold_by_user_id.name or '', on=self._local_date(since),
                       days=self._days_since(since),
                       comment=html2plaintext(review.hold_comment or '').strip())
        elif status == 'returned':
            history = self._last_history(bill, 'returned')
            row.update(step=history.description or '', by=history.done_by.name or '',
                       returned_to=history.todo_by.name or '',
                       on=self._local_date(history.validation_date),
                       comment=(history.comment or '').strip())
        elif status == 'cancelled':
            user, date = self._cancel_info(bill)
            row.update(step=self._bill_stage(bill), by=user, on=self._local_date(date))
        elif status == 'draft':
            row.update(step=self._bill_stage(bill), by=bill.create_uid.name or '',
                       on=self._local_date(bill.create_date),
                       days=self._days_since(bill.create_date))
        return row

    def _bill_stage(self, bill):
        if 'sub_status_id' in bill._fields and bill.sub_status_id:
            return bill.sub_status_id.display_name
        return self._selection_label(bill, 'state')
