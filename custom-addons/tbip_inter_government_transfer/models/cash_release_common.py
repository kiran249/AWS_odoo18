from odoo import models, fields


class CashReleaseCommon(models.AbstractModel):
    _inherit = 'cash.release.common'

    def _payment_utilisation(self, organisation, date_from=None, date_to=None):
        """Include posted Inter-Government Transfer entries in Utilized Cash Release."""
        res = super()._payment_utilisation(organisation, date_from=date_from, date_to=date_to)
        igt_total = self._inter_government_transfer_utilisation(organisation, date_from=date_from, date_to=date_to)
        return res + igt_total

    def _inter_government_transfer_utilisation(self, organisation, date_from=None, date_to=None):
        """What one organisation transferred out via Inter-Government Transfer
        over a period, in company currency."""
        self.ensure_one()
        org_id = self._origin_id(organisation)
        date_from = date_from or self.date_from
        date_to = date_to or self.date_to
        if not (org_id and date_from and date_to):
            return 0.0

        domain = [
            ('inter_government_transfer', '=', True),
            ('state', '=', 'posted'),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            
            ('segment1_from', '=', org_id),
            
        ]
        moves = self.env['account.move'].search(domain)
        
        total = 0.0
        for move in moves:
            amount = abs(move.amount)
            
            if move.currency_id and move.company_currency_id and move.currency_id != move.company_currency_id:
                amount = move.currency_id._convert(
                    amount, move.company_currency_id, move.company_id, move.date or fields.Date.context_today(move)
                )
            total += amount
            
        return max(total, 0.0)
