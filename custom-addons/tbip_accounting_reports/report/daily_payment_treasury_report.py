from odoo import models


class DailyPaymentTreasuryReport(models.AbstractModel):
    _name = 'report.tbip_accounting_reports.daily_treasury_report_pdf'
    _description = 'Daily Report on Payments by Treasury'

    def _get_report_values(self, docids, data=None):
        Wizard = self.env['daily.payment.treasury.report.wizard']

        wizard_id = (data or {}).get('wizard_id')
        wizard = Wizard.browse(wizard_id or docids[:1]).exists()
        wizard.ensure_one()

        values = wizard._get_report_values()

        values.update({
            'doc_ids': wizard.ids,
            'doc_model': 'daily.payment.treasury.report.wizard',
            'docs': wizard,
        })

        return values