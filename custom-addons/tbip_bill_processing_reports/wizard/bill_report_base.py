from collections import OrderedDict

from odoo import api, models, fields, _
from odoo.exceptions import ValidationError

# Bill status used by the reports, from the bill approval (tier validation).
STATUS_LABELS = OrderedDict([
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
    ('pending', 'Pending'),
    ('hold', 'On Hold'),
])


class BillProcessingReportBase(models.AbstractModel):
    """Common filters and data of the bill processing (T08) reports.

    Bills = vendor bills (not cancelled) dated in the period, filtered on
    treasury, organization and bill type. Bills are read with the user's
    rights, so the treasury record rules apply.

    Status of a bill:
      - Approved: approval validated, or the bill is posted.
      - Rejected: approval rejected.
      - On Hold: approval put on hold.
      - Pending: sent for approval and waiting on an approver.
    Draft bills not sent for approval have no status and are left out."""
    _name = 'bill.processing.report.base'
    _inherit = ['bill.processing.report.mixin']
    _description = 'Bill Processing Report Base'

    _report_filename = 'Bill_Report'

    date_from = fields.Date(
        string='Date From', required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(
        string='Date To', required=True, default=fields.Date.context_today)
    treasury_type = fields.Selection(
        selection=lambda self: self.env['account.move']._fields['treasury_type']._description_selection(self.env),
        string='Treasury', help="Leave empty for all treasuries.")
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Sub units are included.")
    bill_type_id = fields.Many2one('bill.type', string='Bill Type')
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_label')

    _filter_fields = ['date_from', 'date_to', 'treasury_type', 'department_id', 'bill_type_id']

    @api.depends(lambda self: self._filter_fields)
    def _compute_filter_label(self):
        for rec in self:
            rec.filter_label = rec._build_filter_label(rec._filter_fields)

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError(_("Date From must be before Date To."))

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _get_bill_domain(self):
        domain = [
            ('move_type', '=', 'in_invoice'),
            ('state', '!=', 'cancel'),
            # Bill date, or the accounting date for drafts without one.
            '|', '&', ('invoice_date', '>=', self.date_from), ('invoice_date', '<=', self.date_to),
            '&', ('invoice_date', '=', False),
            '&', ('date', '>=', self.date_from), ('date', '<=', self.date_to),
        ]
        if self.treasury_type:
            domain.append(('treasury_type', '=', self.treasury_type))
        if self.department_id:
            domain.append(('segment1', 'child_of', self.department_id.id))
        if self.bill_type_id:
            domain.append(('bill_type_id', '=', self.bill_type_id.id))
        return domain

    def _get_bills(self, domain=None):
        return self.env['account.move'].search(
            self._get_bill_domain() + list(domain or []),
            order='invoice_date, date, name')

    def _bill_history(self, bill):
        """Approval history of the bill, oldest first. Kept when a
        rejected bill is set back to draft and its reviews are removed."""
        return bill.sudo().move_history_ids.sorted(
            lambda h: (h.validation_date or fields.Datetime.now(), h.sequence, h.id))

    def _last_history(self, bill, status):
        return self._bill_history(bill).filtered(lambda h: h.status == status)[-1:]

    def _bill_status(self, bill):
        if bill.validation_status == 'rejected' or bill.rejected:
            return 'rejected'
        last = self._bill_history(bill)[-1:]
        if bill.state == 'draft' and bill.validation_status not in ('waiting', 'pending') \
                and last.status == 'rejected':
            return 'rejected'
        if bill.validation_status == 'hold':
            return 'hold'
        if bill.validation_status == 'validated' or bill.state == 'posted':
            return 'approved'
        if bill.validation_status in ('waiting', 'pending'):
            return 'pending'
        return False

    def _bills_with_status(self, statuses, bills=None):
        bills = self._get_bills() if bills is None else bills
        return bills.filtered(lambda b: self._bill_status(b) in statuses)

    def _get_reviews(self, bills):
        """{bill id: tier reviews ordered by step}. Read with sudo: only
        the names and dates of the steps are printed."""
        result = {}
        if not bills:
            return result
        reviews = self.env['tier.review'].sudo().search(
            [('model', '=', 'account.move'), ('res_id', 'in', bills.ids)],
            order='sequence, id')
        for review in reviews:
            result.setdefault(review.res_id, self.env['tier.review'])
            result[review.res_id] |= review
        return result

    def _bill_amount(self, bill):
        """Bill total in the company currency."""
        return abs(bill.amount_total_signed)

    def _days_since(self, value):
        if not value:
            return 0
        day = fields.Datetime.context_timestamp(self, value).date() \
            if isinstance(value, fields.datetime) else value
        return (fields.Date.context_today(self) - day).days

    def _local_date(self, value):
        if not value:
            return False
        return fields.Datetime.context_timestamp(self, value).date()

    def _bill_row(self, bill):
        return {
            # Draft bills have no number yet ("/"): their reference instead.
            'bill_no': (bill.name if bill.name and bill.name != '/' else bill.ref) or '',
            'bill_date': bill.invoice_date or bill.date,
            'treasury': self._selection_label(bill, 'treasury_type'),
            'organization': bill.segment1.display_name or '',
            'bill_type': bill.bill_type_id.display_name or '',
            'vendor': bill.partner_id.display_name or '',
            'amount': self._bill_amount(bill),
        }

    def _bill_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Bill No.'), 'bill_no', 'text'),
            (_('Bill Date'), 'bill_date', 'date'),
            (_('Treasury'), 'treasury', 'text'),
            (_('Organization'), 'organization', 'text'),
            (_('Bill Type'), 'bill_type', 'text'),
            (_('Vendor / Payee'), 'vendor', 'text'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _number_rows(self, rows):
        for no, row in enumerate(rows, start=1):
            row['no'] = no
        return rows


class BillPeriodReportBase(models.AbstractModel):
    """Bills of one status, period wise, treasury wise and organization
    wise: a summary by month / treasury / organization, then the list."""
    _name = 'bill.period.report.base'
    _inherit = ['bill.processing.report.base']
    _description = 'Bill Period Report Base'

    _statuses = ()

    group_by_month = fields.Boolean(
        string='Summary by Month', default=True,
        help="Split the summary by month. Off: one line per treasury and organization for the whole period.")

    _filter_fields = ['date_from', 'date_to', 'treasury_type', 'department_id', 'bill_type_id']

    def _get_summary_columns(self):
        columns = [(_('Treasury'), 'treasury', 'text'),
                   (_('Organization'), 'organization', 'text'),
                   (_('Number of Bills'), 'count', 'int'),
                   (_('Amount'), 'amount', 'amount')]
        if self._summary_by_bill_type():
            columns.insert(0, (_('Bill Type'), 'bill_type', 'text'))
        if self.group_by_month:
            columns.insert(0, (_('Month'), 'month', 'text'))
        return columns

    def _summary_by_bill_type(self):
        return False

    def _get_target_bills(self):
        return self._bills_with_status(self._statuses)

    def _extra_row(self, bill, reviews):
        """Columns added by each report (approver, reason...)."""
        return {}

    def _get_columns(self):
        return self._bill_columns()

    def _get_sections(self):
        self.ensure_one()
        bills = self._get_target_bills()
        reviews = self._get_reviews(bills)
        rows, groups = [], OrderedDict()
        for bill in bills:
            row = self._bill_row(bill)
            row.update(self._extra_row(bill, reviews.get(bill.id, self.env['tier.review'])))
            rows.append(row)
            month = row['bill_date'].strftime('%m/%Y')
            by_type = self._summary_by_bill_type()
            key = (month if self.group_by_month else '', row['bill_type'] if by_type else '',
                   row['treasury'], row['organization'])
            group = groups.setdefault(key, {'month': key[0], 'bill_type': key[1], 'treasury': key[2],
                                            'organization': key[3], 'count': 0, 'amount': 0.0})
            group['count'] += 1
            group['amount'] += row['amount']
        summary = sorted(groups.values(), key=lambda g: (
            g['month'][3:] + g['month'][:2], g['bill_type'], g['treasury'], g['organization']))
        return [
            {'title': _('Summary'), 'rows': summary,
             'columns': self._get_summary_columns(),
             'totals': self._sum_totals(summary, ('count', 'amount'))},
            {'title': _('Details'), 'rows': self._number_rows(rows),
             'totals': self._sum_totals(rows, ('amount',))},
        ]
