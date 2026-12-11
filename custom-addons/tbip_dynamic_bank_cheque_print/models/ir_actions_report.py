from odoo import models

CHEQUE_REPORT = 'tbip_dynamic_bank_cheque_print.cheque_print_template'


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        """Cheque PDF: use the paper format (= exact cheque size) of the design being printed."""
        report = self._get_report(report_ref)
        if report.report_name == CHEQUE_REPORT and res_ids:
            ids = [res_ids] if isinstance(res_ids, int) else list(res_ids)
            wizard = self.env['cheque.print'].browse(ids[:1]).exists()
            paperformat = wizard.bank_cheque_id.paperformat_id
            if paperformat:
                self = self.with_context(cheque_paperformat_id=paperformat.id)
        return super(IrActionsReport, self)._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def get_paperformat(self):
        paperformat_id = self.env.context.get('cheque_paperformat_id')
        if paperformat_id and self.report_name == CHEQUE_REPORT:
            paperformat = self.env['report.paperformat'].browse(paperformat_id).exists()
            if paperformat:
                return paperformat
        return super().get_paperformat()
