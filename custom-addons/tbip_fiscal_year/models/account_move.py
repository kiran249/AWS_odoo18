from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    fiscal_period_id = fields.Many2one('account.fiscal.period', string='Fiscal Period',
        compute='_compute_fiscal_period', store=True, index=True, readonly=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year',
        compute='_compute_fiscal_period', store=True, index=True, readonly=True)
    fiscal_closing_year_id = fields.Many2one('account.fiscal.year', string='Closing of Fiscal Year',
        readonly=True, copy=False, index=True,
        help='Set on the year-end closing entry (and its reversal).')

    @api.depends('date', 'company_id')
    def _compute_fiscal_period(self):
        Period = self.env['account.fiscal.period'].sudo()
        by_company = defaultdict(lambda: self.browse())
        for move in self:
            by_company[move.company_id] |= move
        for company, moves in by_company.items():
            dates = [d for d in moves.mapped('date') if d]
            periods = Period.browse()
            if company and dates:
                periods = Period.search([
                    ('company_id', '=', company.id),
                    ('date_from', '<=', max(dates)), ('date_to', '>=', min(dates)),
                ], order='special asc, date_from asc')
            for move in moves:
                period = next((p for p in periods if move.date and p.date_from <= move.date <= p.date_to),
                              Period.browse())
                move.fiscal_period_id = period
                move.fiscal_year_id = period.fiscalyear_id

    @api.model
    def _check_period_open(self, date, company=None, journal=None):
        skip = self.env.user.has_group('tbip_fiscal_year.group_allow_post_closed_periods')
        if skip:
            return
        company = company or self.env.company
        period = self.env['account.fiscal.period'].sudo().search([
            ('date_from', '<=', date),
            ('date_to', '>=', date),
            ('company_id', '=', company.id),
        ], limit=1)
        if not period:
            raise UserError(_("There is no valid Fiscal Period available for the selected date."))
        if period._user_can_post(journal):
            return
        if period.state == 'soft_close':
            raise UserError(_(
                "Period %s is soft-closed. Only accounting administrators or users allowed on the "
                "period can post or modify its entries.", period.display_name))
        raise UserError(_("Posting or modifying this entry is not allowed as its Accounting Period "
                          "(%s) is Closed", period.display_name))

    def _check_moves_period_open(self):
        for move in self:
            # year-end closing entry is posted by the closing process itself (always under sudo)
            if move.fiscal_closing_year_id and self.env.su:
                continue
            move._check_period_open(move.date, move.company_id, move.journal_id)

    def button_cancel(self):
        self._check_moves_period_open()
        return super().button_cancel()

    def button_draft(self):
        self._check_moves_period_open()
        return super().button_draft()

    def action_post(self):
        self._check_moves_period_open()
        return super().action_post()
