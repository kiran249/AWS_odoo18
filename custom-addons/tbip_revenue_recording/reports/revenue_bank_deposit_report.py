from odoo import api, models


class RevenueBankDepositReport(models.AbstractModel):
    _name = "report.tbip_revenue_recording.revenue_bank_deposit_report"
    _description = "Revenue Bank Deposit Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        wizard = self.env["revenue.bank.deposit.report.wizard"].browse(docids)[:1]
        if not wizard:
            return {}
        values = wizard._get_report_values()
        values["doc_ids"] = docids
        return values