from odoo import api, models


class InvestmentReportPDF(models.AbstractModel):
    _name = 'report.tbip_investment_registration.investment_report_pdf'
    _description = 'Investment Report PDF'

    def _get_currency_totals(self, investments):
        totals = {}

        for investment in investments:
            currency = investment.currency_id

            if currency.id not in totals:
                totals[currency.id] = {
                    'currency': currency,
                    'amount': 0.0,
                    'expected_return': 0.0,
                }

            totals[currency.id]['amount'] += investment.amount
            totals[currency.id]['expected_return'] += investment.expected_return

        return list(totals.values())

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}

        investments = self.env['investment.registration'].browse(
            data.get('investment_ids', [])
        )

        return {
            'doc_ids': investments.ids,
            'doc_model': 'investment.registration',
            'docs': investments,
            'currency_totals': self._get_currency_totals(investments),
            'date_from': data.get('date_from'),
            'date_to': data.get('date_to'),
            'report_date': data.get('report_date'),
        }