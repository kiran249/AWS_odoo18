from odoo import models, fields, _


class BillPendingReportWizard(models.TransientModel):
    """T4596: period wise, department wise, treasury wise pending bills."""
    _name = 'bill.pending.report.wizard'
    _inherit = ['bill.period.report.base']
    _description = 'Pending Bills Report Wizard'

    _report_title = 'Pending Bills Report'
    _report_content_field = 'pending_bills_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_pending'
    _report_filename = 'Pending_Bills'
    _statuses = ('pending',)

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.pending.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.pending_bills_content}}
    pending_bills_content = fields.Char(string='Pending Bills Table')

    def _get_columns(self):
        return self._bill_columns()[:-1] + [
            (_('Pending At Step'), 'step', 'text'),
            (_('Pending With'), 'pending_with', 'text'),
            (_('Pending Since'), 'since', 'date'),
            (_('Days Pending'), 'days', 'int'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _extra_row(self, bill, reviews):
        review = reviews.filtered(lambda r: r.status == 'pending')[:1]
        since = review.assigned_datetime or review.create_date
        return {
            'step': review.definition_id.name or review.name or '',
            'pending_with': ', '.join(review.reviewer_ids.mapped('name')),
            'since': self._local_date(since),
            'days': self._days_since(since),
        }
