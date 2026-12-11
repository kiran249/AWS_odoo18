import json
import calendar
from datetime import date
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import date, timedelta


class AccountPayment(models.Model):
    _inherit = 'account.payment'
    
    def _check_cash_limit_release_plan(self):
        """Validate Cash Limit Release Plan before posting an outbound payment."""
        for rec in self:
            if rec.payment_type != 'outbound' or not rec.segment1:
                continue

            payment_date = rec.date

            release_line = self.env['cash.release.t2.line'].search([
                ('segment1', '=', rec.segment1.id),
                ('release_id.state', '=', 'approved'),
                ('release_id.date_from', '<=', payment_date),
                ('release_id.date_to', '>=', payment_date),
            ], limit=1)

            if not release_line:
                raise UserError(_(
                    "Cannot post payment! No approved Cash Release"
                    "found for organisation '%s' on %s."
                ) % (rec.segment1.name, payment_date))

            available = release_line.available_payment_amount

            if rec.amount > available:
                raise UserError(_(
                    "Cannot post payment! The payment amount (%s) exceeds the "
                    "available Cash Limit Balance (%s) for the period %s to %s."
                ) % (rec.amount, available, release_line.release_id.date_from, release_line.release_id.date_to))

    def action_post(self):
        if self.env.company.enable_cash_plan_control:
            self._check_cash_limit_release_plan()
        return super(AccountPayment, self).action_post()

    def write(self, vals):
        # capture records that are transitioning draft -> pending_approval
        to_check = self.browse()
        if vals.get('state') == 'pending_approval':
            to_check = self.filtered(
                lambda p: p.state == 'draft' and p.company_id.enable_cash_plan_control
            )

        res = super(AccountPayment, self).write(vals)

        if to_check:
            to_check._check_cash_limit_release_plan()
        return res