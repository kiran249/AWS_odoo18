from odoo import models, fields, _


class BillApprovedReportWizard(models.TransientModel):
    """T4598: period wise, department wise, treasury wise approved bills."""
    _name = 'bill.approved.report.wizard'
    _inherit = ['bill.period.report.base']
    _description = 'Approved Bills Report Wizard'

    _report_title = 'Approved Bills Report'
    _report_content_field = 'approved_bills_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_approved'
    _report_filename = 'Approved_Bills'
    _statuses = ('approved',)

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.approved.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.approved_bills_content}}
    approved_bills_content = fields.Char(string='Approved Bills Table')

    def _get_columns(self):
        return self._bill_columns()[:-1] + [
            (_('Final Approver'), 'approver', 'text'),
            (_('Approved On'), 'approved_on', 'date'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _extra_row(self, bill, reviews):
        last = reviews.filtered(lambda r: r.status == 'approved').sorted(
            lambda r: (r.reviewed_date or fields.Datetime.now(), r.sequence))[-1:]
        return {
            'approver': last.done_by.name or '',
            'approved_on': self._local_date(last.reviewed_date),
        }
