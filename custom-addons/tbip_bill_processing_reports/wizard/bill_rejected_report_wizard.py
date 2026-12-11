from odoo import models, fields, _
from odoo.tools import html2plaintext


class BillRejectedReportWizard(models.TransientModel):
    """T4597: period wise, department wise, treasury wise rejected bills."""
    _name = 'bill.rejected.report.wizard'
    _inherit = ['bill.period.report.base']
    _description = 'Rejected Bills Report Wizard'

    _report_title = 'Rejected Bills Report'
    _report_content_field = 'rejected_bills_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_rejected'
    _report_filename = 'Rejected_Bills'
    _statuses = ('rejected',)

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.rejected.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.rejected_bills_content}}
    rejected_bills_content = fields.Char(string='Rejected Bills Table')

    def _get_columns(self):
        return self._bill_columns()[:-1] + [
            (_('Rejected At Step'), 'step', 'text'),
            (_('Rejected By'), 'rejected_by', 'text'),
            (_('Rejected On'), 'rejected_on', 'date'),
            (_('Reason'), 'reason', 'text'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _extra_row(self, bill, reviews):
        review = reviews.filtered(lambda r: r.status == 'rejected')[-1:]
        reason = review.comment or html2plaintext(bill.rejected_message or '')
        return {
            'step': review.definition_id.name or review.name or '',
            'rejected_by': review.done_by.name or '',
            'rejected_on': self._local_date(review.reviewed_date),
            'reason': (reason or '').strip(),
        }
