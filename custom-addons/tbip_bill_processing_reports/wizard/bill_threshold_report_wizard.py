from odoo import models, fields, _

from .bill_report_base import STATUS_LABELS


class BillThresholdReportWizard(models.TransientModel):
    """T4599: period wise, department wise, treasury wise bills above the
    Encumbrance / Commitment Threshold (Settings), whatever their status."""
    _name = 'bill.threshold.report.wizard'
    _inherit = ['bill.period.report.base']
    _description = 'Bills Beyond Threshold Report Wizard'

    _report_title = 'Bills Beyond Threshold'
    _report_content_field = 'threshold_bills_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_threshold'
    _report_filename = 'Bills_Beyond_Threshold'
    _statuses = tuple(STATUS_LABELS)

    threshold_amount = fields.Monetary(
        string='Threshold Amount', currency_field='currency_id',
        compute='_compute_threshold_amount',
        help="Encumbrance / Commitment Threshold from the Settings: bills "
             "with a total (company currency) above this amount.")
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    status = fields.Selection(
        list(STATUS_LABELS.items()), string='Status',
        help="Leave empty for all statuses (draft bills not sent for approval are left out).")

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.threshold.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.threshold_bills_content}}
    threshold_bills_content = fields.Char(string='Bills Beyond Threshold Table')

    _filter_fields = ['date_from', 'date_to', 'threshold_amount', 'status',
                      'treasury_type', 'department_id', 'bill_type_id']

    def _compute_threshold_amount(self):
        threshold = float(self.env['ir.config_parameter'].sudo().get_param(
            'tbip_purchase_extension.threshold_limit', default=0.0) or 0.0)
        for rec in self:
            rec.threshold_amount = threshold

    def _get_target_bills(self):
        bills = self._bills_with_status((self.status,) if self.status else self._statuses)
        return bills.filtered(lambda b: self._bill_amount(b) > self.threshold_amount)

    def _get_columns(self):
        return self._bill_columns()[:-1] + [
            (_('Status'), 'status', 'text'),
            (_('Above Threshold By'), 'excess', 'amount'),
            (_('Amount'), 'amount', 'amount'),
        ]

    def _extra_row(self, bill, reviews):
        return {
            'status': _(STATUS_LABELS.get(self._bill_status(bill), '')),
            'excess': self._bill_amount(bill) - self.threshold_amount,
        }
