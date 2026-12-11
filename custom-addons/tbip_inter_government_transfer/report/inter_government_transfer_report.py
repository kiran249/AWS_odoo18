from odoo import api, models
from datetime import date


class InterGovernmentTransferReportPDF(models.AbstractModel):
    _name = 'report.tbip_inter_government_transfer.igt_report_pdf'
    _description = 'Inter-Government Transfer Report PDF'

    @api.model
    def _get_currency_totals(self, transfers):
        totals = {}

        for move in transfers:
            currency = move.currency_id

            if currency.id not in totals:
                totals[currency.id] = {
                    'currency': currency,
                    'amount': 0.0,
                }

            totals[currency.id]['amount'] += move.amount_total

        return list(totals.values())

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}

        transfer_ids = data.get('transfer_ids', [])

        transfers = self.env['account.move'].browse(transfer_ids).exists()

        date_from = data.get('date_from')
        date_to = data.get('date_to')

        if date_from:
            date_from = date.fromisoformat(date_from)

        if date_to:
            date_to = date.fromisoformat(date_to)

        duration = 0

        if date_from and date_to:
            duration = (date_to - date_from).days + 1

        return {
            'doc_ids': transfers.ids,
            'doc_model': 'account.move',
            'docs': transfers,
            'currency_totals': self._get_currency_totals(transfers),
            'date_from': date_from,
            'date_to': date_to,
            'duration': duration,
            'report_date': date.today(),
        }