from odoo import api, fields, models


class FiscalYearCloseWizard(models.TransientModel):
    _name = 'fiscal.year.close.wizard'
    _description = 'Close Fiscal Year'

    fiscalyear_id = fields.Many2one('account.fiscal.year', required=True, readonly=True)
    company_id = fields.Many2one(related='fiscalyear_id.company_id')
    currency_id = fields.Many2one(related='fiscalyear_id.currency_id')
    net_result = fields.Monetary(related='fiscalyear_id.net_result', currency_field='currency_id')
    retained_earnings_account_id = fields.Many2one(related='fiscalyear_id.retained_earnings_account_id')
    closing_journal_id = fields.Many2one(related='fiscalyear_id.closing_journal_id')
    open_period_count = fields.Integer(compute='_compute_open_period_count')
    require_approval = fields.Boolean(related='fiscalyear_id.require_approval')

    post_closing_entry = fields.Boolean('Post Closing Entry', default=True,
        help='Move income and expense balances to the retained earnings account.')
    reason = fields.Text()

    @api.depends('fiscalyear_id.period_ids.state')
    def _compute_open_period_count(self):
        for wiz in self:
            wiz.open_period_count = len(wiz.fiscalyear_id.period_ids.filtered(lambda p: p.state != 'done'))

    def action_confirm(self):
        self.ensure_one()
        result = self.fiscalyear_id._action_close_year({
            'post_closing_entry': self.post_closing_entry,
            'reason': self.reason,
        })
        if isinstance(result, dict):
            return result
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}