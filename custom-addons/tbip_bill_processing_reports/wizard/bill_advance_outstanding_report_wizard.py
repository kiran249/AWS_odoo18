from collections import OrderedDict

from odoo import models, fields, _


class BillAdvanceOutstandingReportWizard(models.TransientModel):
    """T4608: Ordonator wise list of posted advance bills not yet fully
    settled, with the amount settled, the outstanding amount and the last
    date of settlement."""
    _name = 'bill.advance.outstanding.report.wizard'
    _inherit = ['bill.processing.report.base']
    _description = 'Outstanding Advance Bills Report Wizard'

    _report_title = 'Outstanding Advance Bills'
    _report_content_field = 'advance_outstanding_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_advance_outstanding'
    _report_filename = 'Outstanding_Advance_Bills'

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.advance.outstanding.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.advance_outstanding_content}}
    advance_outstanding_content = fields.Char(string='Outstanding Advance Bills Table')

    def _get_bill_domain(self):
        return super()._get_bill_domain() + [
            ('state', '=', 'posted'),
            ('advance_total', '>', 0),
            ('advance_remaining', '>', 0),
        ]

    def _ordonator(self, bill):
        org = bill.segment1
        if 'ordinator_id' in org._fields and org.ordinator_id:
            return org.ordinator_id.name
        return ''

    def _last_settlements(self, bills):
        """{advance bill id: date of the last posted bill settling it}."""
        result = {}
        if not bills:
            return result
        lines = self.env['account.move.line'].sudo().search([
            ('advance_bill_id', 'in', bills.ids),
            ('move_id.state', '=', 'posted'),
        ])
        for line in lines:
            day = line.move_id.date
            key = line.advance_bill_id.id
            if day and (key not in result or day > result[key]):
                result[key] = day
        return result

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Bill No.'), 'bill_no', 'text'),
            (_('Bill Date'), 'bill_date', 'date'),
            (_('Organization'), 'organization', 'text'),
            (_('Ordonator'), 'ordonator', 'text'),
            (_('Vendor / Payee'), 'vendor', 'text'),
            (_('Advance Category'), 'category', 'text'),
            (_('Last Settlement'), 'last_settlement', 'date'),
            (_('Days Outstanding'), 'days', 'int'),
            (_('Advance Amount'), 'advance', 'amount'),
            (_('Settled'), 'settled', 'amount'),
            (_('Outstanding'), 'outstanding', 'amount'),
        ]

    def _get_summary_columns(self):
        return [
            (_('Ordonator'), 'ordonator', 'text'),
            (_('Number of Bills'), 'count', 'int'),
            (_('Advance Amount'), 'advance', 'amount'),
            (_('Settled'), 'settled', 'amount'),
            (_('Outstanding'), 'outstanding', 'amount'),
        ]

    def _get_sections(self):
        self.ensure_one()
        bills = self._get_bills()
        last = self._last_settlements(bills)
        rows, groups = [], OrderedDict()
        for bill in bills:
            row = self._bill_row(bill)
            category = bill.advance_category_id.display_name if 'advance_category_id' in bill._fields else ''
            row.update({
                'ordonator': self._ordonator(bill),
                'category': category or '',
                'last_settlement': last.get(bill.id, False),
                'days': self._days_since(bill.invoice_date or bill.date),
                'advance': bill.advance_total,
                'settled': bill.advance_consumed_amount,
                'outstanding': bill.advance_remaining,
            })
            rows.append(row)
            key = row['ordonator'] or _('Not Set')
            group = groups.setdefault(key, {'ordonator': key, 'count': 0, 'advance': 0.0,
                                            'settled': 0.0, 'outstanding': 0.0})
            group['count'] += 1
            for k in ('advance', 'settled', 'outstanding'):
                group[k] += row[k]
        summary = sorted(groups.values(), key=lambda g: g['ordonator'])
        return [
            {'title': _('Summary by Ordonator'), 'rows': summary,
             'columns': self._get_summary_columns(),
             'totals': self._sum_totals(summary, ('count', 'advance', 'settled', 'outstanding'))},
            {'title': _('Details'), 'rows': self._number_rows(rows),
             'totals': self._sum_totals(rows, ('advance', 'settled', 'outstanding'))},
        ]
