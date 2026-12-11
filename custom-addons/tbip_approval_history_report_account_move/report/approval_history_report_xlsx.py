from odoo import _, models


class ApprovalHistoryReportXlsx(models.AbstractModel):
    _inherit = 'approval.history.report.xlsx'

    def _get_detail_columns(self, values):
        columns = super()._get_detail_columns(values)
        return self._insert_column_after(
            columns,
            _('Document Status'),
            (_('Payment Status'), 18, self._doc_getter('payment_state'), 'text'),
        )
