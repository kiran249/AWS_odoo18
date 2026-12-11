from odoo import models, fields, _
from odoo.tools import html2plaintext


class BillOnHoldReportWizard(models.TransientModel):
    """T4622: bills put on hold during approval, with who put them on hold,
    why and for how long."""
    _name = 'bill.on.hold.report.wizard'
    _inherit = ['bill.period.report.base']
    _description = 'Bills on Hold Report Wizard'

    _report_title = 'Bills on Hold'
    _report_content_field = 'bills_on_hold_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_on_hold'
    _report_filename = 'Bills_on_Hold'
    _statuses = ('hold',)

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.on.hold.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.bills_on_hold_content}}
    bills_on_hold_content = fields.Char(string='Bills on Hold Table')

    def _get_columns(self):
        return self._bill_columns()[:-1] + [
            (_('On Hold At Step'), 'step', 'text'),
            (_('Put on Hold By'), 'held_by', 'text'),
            (_('On Hold Since'), 'since', 'date'),
            (_('Days on Hold'), 'days', 'int'),
            (_('Hold Comment'), 'comment', 'text'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _extra_row(self, bill, reviews):
        review = reviews.filtered(lambda r: r.status == 'hold')[:1]
        since = review.write_date
        return {
            'step': review.definition_id.name or review.name or '',
            'held_by': review.hold_by_user_id.name or '',
            'since': self._local_date(since),
            'days': self._days_since(since),
            'comment': html2plaintext(review.hold_comment or '').strip(),
        }
