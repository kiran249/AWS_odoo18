import datetime
import pytz
from dateutil.relativedelta import relativedelta

from odoo import fields, models
from odoo.exceptions import ValidationError


class CashDenominationReportWizard(models.TransientModel):
    _name = 'cash.denomination.report.wizard'
    _description = 'Cash Denomination Report Wizard'

    period = fields.Selection(
        [('today', 'Today'),
         ('week', 'This Week'),
         ('month', 'This Month'),
         ('custom', 'Custom Range')],
        string='Period', required=True, default='today')
    date_from = fields.Date(string='From')
    date_to = fields.Date(string='To')
    move_type = fields.Selection(
        [('all', 'All'),
         ('inbound', 'Receipts'),
         ('outbound', 'Payments')],
        string='Type', required=True, default='all')

    def _get_range(self):
        """Return LOCAL date_from, date_to for the chosen period."""
        today = fields.Date.context_today(self)
        if self.period == 'today':
            return today, today
        if self.period == 'week':
            start = today - datetime.timedelta(days=today.weekday())
            return start, start + datetime.timedelta(days=6)
        if self.period == 'month':
            start = today.replace(day=1)
            return start, start + relativedelta(months=1, days=-1)
        if self.period == 'custom':
            if not self.date_from or not self.date_to:
                raise ValidationError(self.env._(
                    'Set both From and To dates for a custom range.'))
            return self.date_from, self.date_to
        return today, today

    def _utc_bounds(self, date_from, date_to):
        """Convert the LOCAL day range to naive-UTC bounds, because the stored
        `date` field is UTC while the user thinks in local dates. This makes
        the report match the local Date column shown in the list."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        local_start = tz.localize(
            datetime.datetime.combine(date_from, datetime.time(0, 0, 0)))
        local_end = tz.localize(
            datetime.datetime.combine(date_to, datetime.time(23, 59, 59)))
        utc_start = local_start.astimezone(pytz.utc).replace(tzinfo=None)
        utc_end = local_end.astimezone(pytz.utc).replace(tzinfo=None)
        return utc_start, utc_end

    def action_view_report(self):
        self.ensure_one()
        date_from, date_to = self._get_range()
        utc_start, utc_end = self._utc_bounds(date_from, date_to)
        domain = [
            ('date', '>=', fields.Datetime.to_string(utc_start)),
            ('date', '<=', fields.Datetime.to_string(utc_end)),
        ]
        if self.move_type != 'all':
            domain.append(('move_type', '=', self.move_type))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Denomination Report'),
            'res_model': 'cash.denomination.transaction.line',
            'view_mode': 'pivot,graph,list',
            'domain': domain,
            'context': {'search_default_group_denomination': 1},
        }
