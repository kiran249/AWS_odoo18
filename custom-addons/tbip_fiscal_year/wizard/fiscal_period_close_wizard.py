from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FiscalPeriodCloseWizard(models.TransientModel):
    _name = 'fiscal.period.close.wizard'
    _description = 'Close Periods up to a Date'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_to = fields.Date('Close Periods up to', required=True)
    period_ids = fields.Many2many('account.fiscal.period', compute='_compute_period_ids',
        string='Periods to Close')
    reason = fields.Text()

    @api.depends('company_id', 'date_to')
    def _compute_period_ids(self):
        Period = self.env['account.fiscal.period']
        for wiz in self:
            if not wiz.date_to:
                wiz.period_ids = Period
                continue
            wiz.period_ids = Period.search([
                ('company_id', '=', wiz.company_id.id),
                ('date_to', '<=', wiz.date_to),
                ('state', '!=', 'done'),
            ], order='date_from')

    def action_confirm(self):
        self.ensure_one()
        periods = self.period_ids
        if not periods:
            raise UserError(_('There is no period to close up to this date.'))
        # check everything first, so that nothing is closed if one period blocks
        periods._assert_no_blocking()
        periods.with_context(fiscal_reason=self.reason).action_close_period()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}