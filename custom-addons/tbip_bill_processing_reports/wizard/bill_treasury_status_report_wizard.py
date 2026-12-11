from collections import OrderedDict

from odoo import models, fields, _


class BillTreasuryStatusReportWizard(models.TransientModel):
    """T4601: treasury wise total bills approved, rejected and pending,
    with the share of each status."""
    _name = 'bill.treasury.status.report.wizard'
    _inherit = ['bill.processing.report.base']
    _description = 'Treasury Bill Status Summary Wizard'

    _report_title = 'Treasury Bill Status Summary'
    _report_content_field = 'treasury_status_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_treasury_status'
    _report_filename = 'Treasury_Bill_Status_Summary'

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.treasury.status.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.treasury_status_content}}
    treasury_status_content = fields.Char(string='Treasury Status Table')

    _count_keys = ('total', 'approved', 'rejected', 'pending', 'hold')
    _amount_keys = ('total_amount', 'approved_amount', 'rejected_amount',
                    'pending_amount', 'hold_amount')

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Treasury'), 'treasury', 'text'),
            (_('Total Bills'), 'total', 'int'),
            (_('Approved'), 'approved', 'int'),
            (_('% Approved'), 'approved_pct', 'percent'),
            (_('Rejected'), 'rejected', 'int'),
            (_('% Rejected'), 'rejected_pct', 'percent'),
            (_('Pending'), 'pending', 'int'),
            (_('% Pending'), 'pending_pct', 'percent'),
            (_('On Hold'), 'hold', 'int'),
            (_('% On Hold'), 'hold_pct', 'percent'),
        ]

    def _get_amount_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Treasury'), 'treasury', 'text'),
            (_('Total Amount'), 'total_amount', 'amount'),
            (_('Approved Amount'), 'approved_amount', 'amount'),
            (_('Rejected Amount'), 'rejected_amount', 'amount'),
            (_('Pending Amount'), 'pending_amount', 'amount'),
            (_('On Hold Amount'), 'hold_amount', 'amount'),
        ]

    def _add_percents(self, row):
        for key in ('approved', 'rejected', 'pending', 'hold'):
            row['%s_pct' % key] = self._percent(row[key], row['total'])
        return row

    def _get_sections(self):
        self.ensure_one()
        groups = OrderedDict()
        for bill in self._get_bills():
            status = self._bill_status(bill)
            if not status:
                continue
            treasury = self._selection_label(bill, 'treasury_type') or _('Not Set')
            row = groups.setdefault(treasury, dict(
                {k: 0 for k in self._count_keys + self._amount_keys}, treasury=treasury))
            amount = self._bill_amount(bill)
            row['total'] += 1
            row['total_amount'] += amount
            row[status] += 1
            row['%s_amount' % status] += amount
        # Treasury order as in the selection (State, Provincial, District...), Not Set last.
        order = [label for _value, label in
                 self.env['account.move']._fields['treasury_type']._description_selection(self.env)]
        ordered = sorted(groups.values(), key=lambda r: (
            order.index(r['treasury']) if r['treasury'] in order else len(order)))
        rows = self._number_rows([self._add_percents(r) for r in ordered])
        totals = self._add_percents(self._sum_totals(rows, self._count_keys + self._amount_keys))
        return [
            {'title': _('Number of Bills by Status'), 'rows': rows, 'totals': totals},
            {'title': _('Amount of Bills by Status'), 'rows': rows, 'totals': totals,
             'columns': self._get_amount_columns()},
        ]
