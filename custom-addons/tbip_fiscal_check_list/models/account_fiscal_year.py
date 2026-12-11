from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError

from odoo.addons.tbip_fiscal_year.models.account_fiscal_year import _check_fiscal_manager

CHECK_STATUS = [
    ('not_run', 'Not Run'),
    ('ok', 'OK'),
    ('warning', 'Warning'),
    ('block', 'Blocking'),
]


class FiscalCheckOrganizationMixin(models.AbstractModel):
    """Organizations field shown above the checklist tables of a fiscal year / period.
    The choice belongs to the user (res.users.fiscal_check_organization_ids), so one
    user's filter does not change what another user sees."""
    _name = 'fiscal.check.organization.mixin'
    _description = 'Checklist Organizations filter'

    organization_ids = fields.Many2many('account.analytic.account', string='Organizations',
        compute='_compute_organization_ids', inverse='_inverse_organization_ids',
        help='Counts and "Show" list only the documents of these organizations. '
             'Leave empty to show all. The period close always checks all organizations.')
    allowed_organization_ids = fields.Many2many('account.analytic.account',
        compute='_compute_allowed_organization_ids')

    @api.depends_context('uid')
    def _compute_organization_ids(self):
        orgs = self.env['account.fiscal.check.result']._selected_organizations()
        for rec in self:
            rec.organization_ids = orgs

    def _inverse_organization_ids(self):
        orgs = self[-1].organization_ids
        self.env.user.sudo().write({'fiscal_check_organization_ids': [Command.set(orgs.ids)]})
        self.env['account.fiscal.check.result'].invalidate_model(['shown_count', 'shown_result'])
        self.env['account.fiscal.year'].invalidate_model(['checklist_summary'])
        self.env['account.fiscal.period'].invalidate_model(['checklist_summary'])

    @api.depends_context('uid')
    def _compute_allowed_organization_ids(self):
        allowed = self.env['account.fiscal.check.result']._allowed_organizations()
        for rec in self:
            rec.allowed_organization_ids = allowed


class AccountFiscalYear(models.Model):
    _name = 'account.fiscal.year'
    _inherit = ['account.fiscal.year', 'fiscal.check.organization.mixin']

    check_result_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        string='Closing Checklist')
    # one table per area in the Closing Checklist tab: same model, filtered by area
    check_bills_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'bills')], string='A. Outstanding (Open) Bills')
    check_purchase_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'purchase')], string='C. Open Purchase Orders')
    check_project_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'projects')], string='B. Open Projects')
    check_accounting_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'accounting')], string='Other Accounting Checks')
    check_year_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'fiscal_year')], string='Fiscal Year Checks')
    check_revenue_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'revenue')], string='D. Revenue')
    check_asset_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'assets')], string='E. Assets')
    check_payment_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'payments')], string='F. Payments')
    check_obligation_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'obligations')], string='G. Open Obligations')
    check_reconciliation_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'reconciliation')], string='H. Bank Reconciliation')
    check_budget_ids = fields.One2many('account.fiscal.check.result', 'fiscalyear_id',
        domain=[('area', '=', 'budget')], string='Budget Checks')
    checklist_last_run = fields.Datetime(readonly=True, copy=False)
    checklist_block_count = fields.Integer(compute='_compute_checklist_counts')
    checklist_warning_count = fields.Integer(compute='_compute_checklist_counts')
    checklist_summary = fields.Char(compute='_compute_checklist_summary')

    @api.depends('check_result_ids.result')
    def _compute_checklist_counts(self):
        # all organizations: this is what the year close uses
        for fy in self:
            fy.checklist_block_count = len(fy.check_result_ids.filtered(lambda r: r.result == 'block'))
            fy.checklist_warning_count = len(fy.check_result_ids.filtered(lambda r: r.result == 'warning'))

    @api.depends('check_result_ids.result', 'check_result_ids.shown_result', 'checklist_last_run')
    @api.depends_context('uid')
    def _compute_checklist_summary(self):
        Result = self.env['account.fiscal.check.result']
        for fy in self:
            fy.checklist_summary = (Result._summary_text(fy.check_result_ids, fy.checklist_last_run)
                                    or _('The checklist has not been run yet. Click "Run Checklist".'))

    # ------------------------------------------------------------------
    # Checklist actions
    # ------------------------------------------------------------------
    def _refresh_instruction_check(self):
        """Update only the closing-instruction row of the stored checklist."""
        Result = self.env['account.fiscal.check.result'].sudo()
        handler = self.env['fiscal.check.year'].sudo()
        for fy in self:
            out = handler._issue_closing_instruction(fy, fy.company_id, fy.date_from, fy.date_to)
            for res in Result.search([('fiscalyear_id', '=', fy.id), ('code', '=', 'closing_instruction')]):
                res.with_context(fiscal_check_engine=True).write({
                    'count': out['count'],
                    'result': res.action if out['count'] else 'ok',
                    'note': out.get('note') or False,
                })

    def action_run_checklist(self):
        _check_fiscal_manager(self.env)
        for fy in self:
            self.env['account.fiscal.check.result']._run_checklist(fy)
        return True

    def action_print_check_list(self):
        self.ensure_one()
        if not self.check_result_ids:
            raise UserError(_('Run the checklist first.'))
        return self.env.ref('tbip_fiscal_check_list.action_report_fiscal_check_list').report_action(self)

    # ------------------------------------------------------------------
    # Extensions of tbip_fiscal_year
    # ------------------------------------------------------------------
    def action_open_close_wizard(self):
        action = super().action_open_close_wizard()  # checks access and state first
        self.action_run_checklist()
        return action

    def _assert_no_blocking(self):
        super()._assert_no_blocking()
        for fy in self:
            self.env['account.fiscal.check.result']._run_checklist(fy)
            blocking = fy.check_result_ids.filtered(lambda r: r.result == 'block')
            if blocking:
                raise UserError(_('The year cannot be closed, the checklist has blocking items:\n%s',
                                  '\n'.join('- %s (%s)' % (r.name, r.count) for r in blocking)))

    def _get_closing_report_data(self):
        data = super()._get_closing_report_data()
        data['checks'] = self.check_result_ids
        return data


class AccountFiscalPeriod(models.Model):
    _name = 'account.fiscal.period'
    _inherit = ['account.fiscal.period', 'fiscal.check.organization.mixin']

    check_result_ids = fields.One2many('account.fiscal.check.result', 'period_id', string='Period Checklist')
    # one table per area in the Period Checklist tab: same model, filtered by area
    check_bills_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'bills')], string='A. Outstanding (Open) Bills')
    check_purchase_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'purchase')], string='C. Open Purchase Orders')
    check_project_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'projects')], string='B. Open Projects')
    check_accounting_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'accounting')], string='Other Accounting Checks')
    check_revenue_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'revenue')], string='D. Revenue')
    check_asset_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'assets')], string='E. Assets')
    check_payment_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'payments')], string='F. Payments')
    check_obligation_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'obligations')], string='G. Open Obligations')
    check_reconciliation_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'reconciliation')], string='H. Bank Reconciliation')
    check_budget_ids = fields.One2many('account.fiscal.check.result', 'period_id',
        domain=[('area', '=', 'budget')], string='Budget Checks')
    checklist_last_run = fields.Datetime(readonly=True, copy=False)
    checklist_block_count = fields.Integer(compute='_compute_checklist_status')
    checklist_warning_count = fields.Integer(compute='_compute_checklist_status')
    checklist_status = fields.Selection(CHECK_STATUS, string='Checklist Status', compute='_compute_checklist_status')
    checklist_summary = fields.Char(compute='_compute_checklist_summary')

    @api.depends('check_result_ids.result', 'checklist_last_run')
    def _compute_checklist_status(self):
        for period in self:
            blocks = len(period.check_result_ids.filtered(lambda r: r.result == 'block'))
            warnings = len(period.check_result_ids.filtered(lambda r: r.result == 'warning'))
            period.checklist_block_count = blocks
            period.checklist_warning_count = warnings
            if not period.checklist_last_run:
                period.checklist_status = 'not_run'
            else:
                period.checklist_status = 'block' if blocks else ('warning' if warnings else 'ok')

    @api.depends('check_result_ids.result', 'check_result_ids.shown_result', 'checklist_last_run')
    @api.depends_context('uid')
    def _compute_checklist_summary(self):
        Result = self.env['account.fiscal.check.result']
        for period in self:
            period.checklist_summary = (Result._summary_text(period.check_result_ids, period.checklist_last_run)
                                        or _('The checklist has not been run yet.'))

    # ------------------------------------------------------------------
    # Checklist
    # ------------------------------------------------------------------
    def action_run_checklist(self):
        _check_fiscal_manager(self.env)
        for period in self:
            self.env['account.fiscal.check.result']._run_checklist(period)
        return True

    def _assert_no_blocking(self):
        super()._assert_no_blocking()
        for period in self:
            self.env['account.fiscal.check.result']._run_checklist(period)
            blocking = period.check_result_ids.filtered(lambda r: r.result == 'block')
            if blocking:
                raise UserError(_('Period %(period)s cannot be closed, the checklist has blocking items:\n%(items)s',
                    period=period.display_name,
                    items='\n'.join('- %s (%s)' % (r.name, r.count) for r in blocking)))
