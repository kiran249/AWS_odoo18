import json
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _, Command
from odoo.exceptions import AccessError, UserError, ValidationError

INCOME_TYPES = ('income', 'income_other')
EXPENSE_TYPES = ('expense', 'expense_depreciation', 'expense_direct_cost')
PL_TYPES = INCOME_TYPES + EXPENSE_TYPES

FREQUENCY_MONTHS = {'monthly': 1, 'quarterly': 3, 'half_yearly': 6}

PERIOD_STATES = [
    ('draft', 'Draft'),
    ('open', 'Open'),
    ('soft_close', 'Soft-closed'),
    ('done', 'Closed'),
]
def _check_fiscal_manager(env):
    """Only Fiscal Year Managers can change anything; every other user is view-only."""
    if not (env.su or env.user.has_group('tbip_fiscal_year.group_fiscal_year')):
        raise AccessError(_('Only Fiscal Year Managers can perform this action.'))


class AccountFiscalYear(models.Model):
    _name = 'account.fiscal.year'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'fiscal.closing.mixin']
    _description = 'Fiscal Year'
    _order = 'date_from desc'

    # ------------------------------------------------------------------
    # Existing fields (kept)
    # ------------------------------------------------------------------
    name = fields.Char(string='Name', required=True)
    date_from = fields.Date(string='Start Date', required=True,
        help='Start Date, included in the fiscal year.')
    date_to = fields.Date(string='End Date', required=True,
        help='Ending Date, included in the fiscal year.')
    company_id = fields.Many2one('res.company', string='Organization', required=True,
        default=lambda self: self.env.company)
    code = fields.Char('Code', required=True, tracking=True, default='/')
    period_ids = fields.One2many('account.fiscal.period', 'fiscalyear_id', 'Periods', tracking=True)
    state = fields.Selection(
        [('draft', 'Draft'),
         ('open', 'Open'), ('done', 'Closed')],
        'Status', readonly=True, default='draft', tracking=True)
    comments = fields.Text('Comments')

    # ------------------------------------------------------------------
    # New: header / KPIs
    # ------------------------------------------------------------------
    responsible_id = fields.Many2one('res.users', string='Responsible', tracking=True,
        default=lambda self: self.env.user)
    currency_id = fields.Many2one(related='company_id.currency_id')
    total_income = fields.Monetary(compute='_compute_totals', currency_field='currency_id')
    total_expense = fields.Monetary(compute='_compute_totals', currency_field='currency_id')
    net_result = fields.Monetary(string='Net Profit / Loss', compute='_compute_totals',
        currency_field='currency_id')
    period_count = fields.Integer(compute='_compute_period_stats')
    closed_period_count = fields.Integer(compute='_compute_period_stats')
    closed_period_pct = fields.Float(string='Closed periods (%)', compute='_compute_period_stats')

    # ------------------------------------------------------------------
    # New: closing settings (defaulted from the previous year of the company)
    # ------------------------------------------------------------------
    period_frequency = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly'), ('half_yearly', 'Half-yearly')],
        default=lambda self: self._default_from_previous('period_frequency', 'monthly'), required=True)
    retained_earnings_account_id = fields.Many2one('account.account', string='Retained Earnings Account',
        check_company=True, domain="[('account_type', 'in', ('equity', 'equity_unaffected'))]",
        default=lambda self: self._default_retained_earnings(),
        help='Income and expense balances are moved to this account by the closing entry.')
    closing_journal_id = fields.Many2one('account.journal', string='Closing Journal', check_company=True,
        domain="[('type', '=', 'general')]",
        default=lambda self: self._default_closing_journal())
    closing_group_by = fields.Selection([
        ('account', 'Per Account'),
        ('partner', 'Per Account and Partner'),
        ('analytic', 'Per Account and Analytic Distribution'),
    ], string='Closing Entry Detail', required=True,
        default=lambda self: self._default_from_previous('closing_group_by', 'account'))
    closing_date = fields.Date(help='Date of the closing entry. Defaults to the end date of the year.')
    require_approval = fields.Boolean('Require Approval to Close/Reopen',
        default=lambda self: self._default_from_previous('require_approval', False),
        help='Closing or reopening a period or this year must be approved by another Fiscal Year Manager '
             '(four-eyes rule: requester cannot approve).')

    # ------------------------------------------------------------------
    # New: closing results
    # ------------------------------------------------------------------
    closing_preview_ids = fields.One2many('account.fiscal.closing.preview', 'fiscalyear_id',
        string='Closing Preview')
    closing_move_id = fields.Many2one('account.move', string='Closing Entry', readonly=True, copy=False)
    audit_log_ids = fields.One2many('account.fiscal.audit.log', 'fiscalyear_id', string='Audit Log')
    
    _sql_constraints = [
        ('name_company_uniq', 'UNIQUE(name, company_id)',
         'A fiscal year with this name already exists for this company.'),
    ]

    def _previous_year(self, company=None):
        company = company or self.env.company
        return self.sudo().search([('company_id', '=', company.id)], order='date_to desc', limit=1)

    def _default_from_previous(self, fname, fallback):
        prev = self._previous_year()
        return prev[fname] if prev else fallback

    def _default_retained_earnings(self):
        prev = self._previous_year()
        if prev.retained_earnings_account_id:
            return prev.retained_earnings_account_id
        Account = self.env['account.account']
        return Account.search([
            *Account._check_company_domain(self.env.company),
            ('account_type', '=', 'equity_unaffected'),
        ], limit=1)

    def _default_closing_journal(self):
        prev = self._previous_year()
        if prev.closing_journal_id:
            return prev.closing_journal_id
        return self.env['account.journal'].search([
            ('company_id', '=', self.env.company.id), ('type', '=', 'general'), ('code', '=', 'YEC'),
        ], limit=1)

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    def _pl_move_line_domain(self, include_closing=False):
        self.ensure_one()
        domain = [
            ('company_id', '=', self.company_id.id),
            ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ]
        if not include_closing:
            domain.append(('move_id.fiscal_closing_year_id', '=', False))
        return domain

    @api.depends('date_from', 'date_to', 'company_id')
    def _compute_totals(self):
        AML = self.env['account.move.line']
        for fy in self:
            if not (fy.id and fy.date_from and fy.date_to and fy.company_id):
                fy.total_income = fy.total_expense = fy.net_result = 0.0
                continue
            base = fy._pl_move_line_domain()
            income = AML._read_group(base + [('account_id.account_type', 'in', INCOME_TYPES)],
                                     aggregates=['balance:sum'])[0][0] or 0.0
            expense = AML._read_group(base + [('account_id.account_type', 'in', EXPENSE_TYPES)],
                                      aggregates=['balance:sum'])[0][0] or 0.0
            fy.total_income = -income
            fy.total_expense = expense
            fy.net_result = -income - expense

    @api.depends('period_ids.state')
    def _compute_period_stats(self):
        for fy in self:
            total = len(fy.period_ids)
            closed = len(fy.period_ids.filtered(lambda p: p.state == 'done'))
            fy.period_count = total
            fy.closed_period_count = closed
            fy.closed_period_pct = (closed * 100.0 / total) if total else 0.0

    # ------------------------------------------------------------------
    # Constraints / onchange (existing behaviour kept)
    # ------------------------------------------------------------------
    @api.constrains('date_from', 'date_to', 'company_id')
    def _check_dates(self):
        '''
        Check interleaving between fiscal years.
        There are 3 cases to consider:

        s1   s2   e1   e2
        (    [----)----]

        s2   s1   e2   e1
        [----(----]    )

        s1   s2   e2   e1
        (    [----]    )
        '''
        for fy in self:
            if fy.date_to < fy.date_from:
                raise ValidationError(_('The ending date must not be prior to the starting date.'))
            domain = [
                ('id', '!=', fy.id),
                ('company_id', '=', fy.company_id.id),
                '|', '|',
                '&', ('date_from', '<=', fy.date_from), ('date_to', '>=', fy.date_from),
                '&', ('date_from', '<=', fy.date_to), ('date_to', '>=', fy.date_to),
                '&', ('date_from', '>=', fy.date_from), ('date_to', '<=', fy.date_to),
            ]
            if self.sudo().search_count(domain) > 0:
                raise ValidationError(_('You can not have an overlap between two fiscal years, '
                                        'please correct the start and/or end dates of your fiscal years.'))

    @api.onchange('name')
    def _onchange_fiscal_year_id(self):
        if self.name:
            self.code = 'FY/' + str(self.name)

    # ------------------------------------------------------------------
    # Existing state actions (kept, with audit trail)
    # ------------------------------------------------------------------
    def open(self):
        _check_fiscal_manager(self.env)
        for rec in self:
            changed = rec.period_ids.filtered(lambda p: p.state != 'open')
            rec.write({'state': 'open'})
            rec.period_ids.write({'state': 'open'})
            changed._log_audit('open_period', details=_('Opened with the fiscal year'))
            rec._log_audit('open')

    def set_to_draft(self):
        _check_fiscal_manager(self.env)
        for rec in self:
            if rec.closing_move_id:
                raise UserError(_('%s has a posted closing entry. Use "Reopen" (with a reason) instead.',
                                  rec.display_name))
            changed = rec.period_ids.filtered(lambda p: p.state != 'draft')
            rec.write({'state': 'draft'})
            rec.period_ids.write({'state': 'draft'})
            changed._log_audit('set_draft', details=_('Set to draft with the fiscal year'))
            rec._log_audit('set_draft')

    def done(self):
        _check_fiscal_manager(self.env)
        for rec in self:
            rec.period_ids.write({'special': False})
            rec.write({'state': 'done'})
            rec.period_ids.write({'state': 'done'})

    # ------------------------------------------------------------------
    # Period generation (existing methods kept: create_periods / create_period3)
    # ------------------------------------------------------------------
    def create_period(self, interval=1):
        _check_fiscal_manager(self.env)
        Period = self.env['account.fiscal.period']
        for fy in self:
            if fy.period_ids.filtered(lambda p: p.state != 'draft'):
                raise UserError(_('Periods can only be regenerated while all periods of %s are in Draft.',
                                  fy.display_name))
            if any(p.entry_count or p.draft_entry_count for p in fy.period_ids):
                raise UserError(_('Periods of %s already contain journal entries; they cannot be regenerated.',
                                  fy.display_name))
            fy.period_ids.unlink()  # Remove existing periods

            ds = fy.date_from
            date_to = fy.date_to
            index = 1
            vals_list = []
            while ds <= date_to:
                de = ds + relativedelta(months=interval, days=-1)
                if de > date_to:
                    de = date_to
                vals_list.append({
                    'sequence': index,
                    'code': '%02d/%s' % (index, ds.strftime('%Y')),
                    'date_from': ds,
                    'date_to': de,
                    'fiscalyear_id': fy.id,
                    'state': 'open' if fy.state == 'open' else 'draft',
                })
                ds = ds + relativedelta(months=interval)
                index += 1
            Period.create(vals_list)
            fy.period_frequency = {1: 'monthly', 3: 'quarterly', 6: 'half_yearly'}.get(interval, fy.period_frequency)
            fy._recompute_move_periods()

    def create_periods(self):
        """Create monthly periods"""
        self.create_period(interval=1)

    def create_period3(self):
        """Create quarterly periods"""
        self.create_period(interval=3)

    def create_period6(self):
        """Create half-yearly periods"""
        self.create_period(interval=6)

    def _recompute_move_periods(self):
        Move = self.env['account.move']
        for fy in self:
            moves = Move.sudo().search([
                ('company_id', '=', fy.company_id.id),
                ('date', '>=', fy.date_from), ('date', '<=', fy.date_to),
            ])
            if moves:
                self.env.add_to_compute(Move._fields['fiscal_period_id'], moves)
                self.env.add_to_compute(Move._fields['fiscal_year_id'], moves)
        Move.flush_model(['fiscal_period_id', 'fiscal_year_id'])

    # ------------------------------------------------------------------
    # Closing preview
    # ------------------------------------------------------------------
    def _get_closing_lines(self):
        """Return the closing lines: list of dicts with account_id, partner_id,
        analytic_distribution and balance (balance of the year to be zeroed)."""
        self.ensure_one()
        AML = self.env['account.move.line']
        domain = self._pl_move_line_domain() + [('account_id.account_type', 'in', PL_TYPES)]
        result = []
        if self.closing_group_by == 'analytic':
            data = {}
            for line in AML.search_read(domain, ['account_id', 'balance', 'analytic_distribution']):
                dist = line['analytic_distribution'] or False
                key = (line['account_id'][0], json.dumps(dist, sort_keys=True) if dist else '')
                entry = data.setdefault(key, {
                    'account_id': line['account_id'][0], 'partner_id': False,
                    'analytic_distribution': dist, 'balance': 0.0,
                })
                entry['balance'] += line['balance']
            result = list(data.values())
        else:
            groupby = ['account_id'] + (['partner_id'] if self.closing_group_by == 'partner' else [])
            for row in AML._read_group(domain, groupby, ['balance:sum']):
                result.append({
                    'account_id': row[0].id,
                    'partner_id': row[1].id if self.closing_group_by == 'partner' else False,
                    'analytic_distribution': False,
                    'balance': row[-1],
                })
        currency = self.company_id.currency_id
        result = [r for r in result if not currency.is_zero(r['balance'])]
        accounts = {a.id: a for a in self.env['account.account'].browse({r['account_id'] for r in result})}
        result.sort(key=lambda r: (accounts[r['account_id']].code or '', r['partner_id'] or 0))
        return result

    def action_preview_closing(self):
        _check_fiscal_manager(self.env)
        Preview = self.env['account.fiscal.closing.preview'].sudo()
        for fy in self:
            fy.closing_preview_ids.sudo().unlink()
            vals_list = []
            total = 0.0
            for seq, line in enumerate(fy._get_closing_lines(), start=1):
                total += line['balance']
                vals_list.append({
                    'fiscalyear_id': fy.id,
                    'sequence': seq,
                    'account_id': line['account_id'],
                    'partner_id': line['partner_id'],
                    'analytic_distribution': line['analytic_distribution'],
                    'balance': line['balance'],
                    'closing_debit': max(-line['balance'], 0.0),
                    'closing_credit': max(line['balance'], 0.0),
                })
            if vals_list and fy.retained_earnings_account_id \
                    and not fy.company_id.currency_id.is_zero(total):
                vals_list.append({
                    'fiscalyear_id': fy.id,
                    'sequence': len(vals_list) + 1,
                    'account_id': fy.retained_earnings_account_id.id,
                    'is_result_line': True,
                    'balance': 0.0,
                    'closing_debit': max(total, 0.0),
                    'closing_credit': max(-total, 0.0),
                })
            Preview.create(vals_list)
        return True

    def _prepare_closing_move_vals(self):
        self.ensure_one()
        currency = self.company_id.currency_id
        line_cmds = []
        total = 0.0
        label = _('Closing %s', self.name)
        for line in self._get_closing_lines():
            total += line['balance']
            line_cmds.append(Command.create({
                'name': label,
                'account_id': line['account_id'],
                'partner_id': line['partner_id'],
                'analytic_distribution': line['analytic_distribution'],
                'balance': -line['balance'],
            }))
        if not line_cmds:
            return False
        if not currency.is_zero(total):
            line_cmds.append(Command.create({
                'name': _('Result of %s', self.name),
                'account_id': self.retained_earnings_account_id.id,
                'balance': total,
            }))
        return {
            'move_type': 'entry',
            'date': self.closing_date or self.date_to,
            'journal_id': self.closing_journal_id.id,
            'company_id': self.company_id.id,
            'ref': _('Year-end closing %s', self.name),
            'fiscal_closing_year_id': self.id,
            'line_ids': line_cmds,
        }

    # ------------------------------------------------------------------
    # Close fiscal year
    # ------------------------------------------------------------------
    def _assert_no_blocking(self):
        """Hook run before the year is closed; raise UserError to stop the close."""

    def action_open_close_wizard(self):
        self.ensure_one()
        _check_fiscal_manager(self.env)
        if self.state == 'done':
            raise UserError(_('%s is already closed.', self.display_name))
        self.action_preview_closing()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Close Fiscal Year'),
            'res_model': 'fiscal.year.close.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_fiscalyear_id': self.id},
        }

    def _action_close_year(self, options):
        self.ensure_one()
        _check_fiscal_manager(self.env)
        reason = options.get('reason')
        if self.state == 'done':
            raise UserError(_('%s is already closed.', self.display_name))
        if self._needs_approval():
            return self._request_approval('close', reason, options)

        self._assert_no_blocking()

        if options.get('post_closing_entry', True):
            vals = self._prepare_closing_move_vals()
            if vals:
                move = self.env['account.move'].sudo().create(vals)
                move.sudo().action_post()
                self.closing_move_id = move

        to_close = self.period_ids.filtered(lambda p: p.state != 'done')
        if to_close:
            to_close.write({'state': 'done'})
            to_close._log_audit('close_period', reason=reason, details=_('Closed with the fiscal year'))

        self.done()
        self._log_audit('close_year', reason=reason, details=self.closing_move_id and
                        _('Closing entry: %s', self.closing_move_id.name))
        self.message_post(body=_('Fiscal year closed.%s', (' ' + _('Reason: %s', reason)) if reason else ''))
        return True

    # ------------------------------------------------------------------
    # Reopen fiscal year
    # ------------------------------------------------------------------
    def action_reopen(self):
        _check_fiscal_manager(self.env)
        return self._open_reason_wizard('reopen_year', _('Reopen Fiscal Year'))

    def _action_reopen_year(self, reason, delete_closing_entry=False):
        _check_fiscal_manager(self.env)
        for fy in self:
            if fy.state != 'done':
                raise UserError(_('%s is not closed.', fy.display_name))
            later = self.sudo().search([('company_id', '=', fy.company_id.id),
                                        ('date_from', '>', fy.date_to), ('state', '=', 'done')])
            if later:
                raise UserError(_('Reopen the later fiscal years first (latest backwards): %s',
                                  ', '.join(later.mapped('name'))))
            if fy._needs_approval():
                fy._request_approval('reopen', reason, {'delete_closing_entry': delete_closing_entry})
                continue

            details = False
            move = fy.closing_move_id
            if move and move.state == 'posted':
                journal = move.journal_id
                can_delete = delete_closing_entry and not journal.restrict_mode_hash_table \
                    and not move.inalterable_hash
                if can_delete:
                    name = move.name
                    move.sudo().button_draft()
                    move.sudo().with_context(force_delete=True).unlink()
                    details = _('Closing entry %s deleted', name)
                else:
                    reversal = move.sudo()._reverse_moves([{
                        'date': move.date,
                        'ref': _('Reversal of closing %s', fy.name),
                        'fiscal_closing_year_id': fy.id,
                    }], cancel=True)
                    details = _('Closing entry %(move)s reversed by %(rev)s', move=move.name, rev=reversal.name)

            # the period trail must show that the closed periods were reopened with the year
            was_closed = fy.period_ids.filtered(lambda p: p.state == 'done')
            was_other = fy.period_ids.filtered(lambda p: p.state not in ('done', 'open'))
            fy.period_ids.write({'state': 'open'})
            fy.write({'state': 'open', 'closing_move_id': False})
            was_closed._log_audit('reopen_period', reason=reason, details=_('Reopened with the fiscal year'))
            was_other._log_audit('open_period', details=_('Opened with the fiscal year'))
            fy._log_audit('reopen_year', reason=reason, details=details)
            fy.message_post(body=_('Fiscal year reopened. Reason: %s', reason))
        return True

    def _approval_required(self):
        return self.require_approval

    def _audit_values(self):
        return {'fiscalyear_id': self.id, 'company_id': self.company_id.id}

    def _execute_approved_action(self, action, payload, reason):
        if action == 'close':
            payload = dict(payload, reason=reason)
            return self._action_close_year(payload)
        if action == 'reopen':
            return self._action_reopen_year(reason, payload.get('delete_closing_entry'))

    # ------------------------------------------------------------------
    # Other actions
    # ------------------------------------------------------------------
    def action_create_next_year(self):
        self.ensure_one()
        _check_fiscal_manager(self.env)
        start = self.date_to + timedelta(days=1)
        length = relativedelta(self.date_to + timedelta(days=1), self.date_from)
        end = start + length - timedelta(days=1)
        existing = self.search([('company_id', '=', self.company_id.id),
                                ('date_from', '<=', end), ('date_to', '>=', start)], limit=1)
        if existing:
            raise UserError(_('A fiscal year already covers this range: %s', existing.name))
        old_year = str(self.date_from.year)
        if old_year in self.name:
            name = self.name.replace(old_year, str(start.year))
        else:
            name = _('Fiscal Year %s', start.year)
        new_year = self.copy({
            'name': name,
            'code': 'FY/%s' % name,
            'date_from': start,
            'date_to': end,
            'closing_date': False,
            'comments': False,
            'state': 'draft',
        })
        new_year.create_period(interval=FREQUENCY_MONTHS.get(self.period_frequency, 1))
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': new_year.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_generate_periods(self):
        _check_fiscal_manager(self.env)
        for fy in self:
            fy.create_period(interval=FREQUENCY_MONTHS.get(fy.period_frequency, 1))

    def action_create_closing_journal(self):
        self.ensure_one()
        _check_fiscal_manager(self.env)
        Journal = self.env['account.journal'].sudo()
        journal = Journal.search([('company_id', '=', self.company_id.id), ('code', '=', 'YEC')], limit=1)
        if not journal:
            journal = Journal.create({
                'name': _('Year-end Closing'),
                'code': 'YEC',
                'type': 'general',
                'company_id': self.company_id.id,
            })
        self.closing_journal_id = journal
        return True

    def action_view_journal_items(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Journal Items - %s', self.name),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('company_id', '=', self.company_id.id),
                       ('date', '>=', self.date_from), ('date', '<=', self.date_to)],
            'context': {'search_default_posted': 1, 'search_default_group_by_account': 1},
        }

    def action_print_closing_report(self):
        return self.env.ref('tbip_fiscal_year.action_report_fiscal_year_closing').report_action(self)

    # ------------------------------------------------------------------
    # Report data
    # ------------------------------------------------------------------
    def _get_closing_report_data(self):
        self.ensure_one()
        AML = self.env['account.move.line']
        Account = self.env['account.account']
        base = self._pl_move_line_domain()

        def by_account(domain):
            return {acc: bal for acc, bal in AML._read_group(domain, ['account_id'], ['balance:sum'])}

        income = by_account(base + [('account_id.account_type', 'in', INCOME_TYPES)])
        expense = by_account(base + [('account_id.account_type', 'in', EXPENSE_TYPES)])

        # Trial balance: movements of the year before closing, closing, after closing
        before = by_account(base)
        if self.closing_move_id:
            closing = by_account([('move_id', '=', self.closing_move_id.id)])
            closing_source = self.closing_move_id.name
        else:
            closing = {}
            total = 0.0
            for line in self._get_closing_lines():
                acc = Account.browse(line['account_id'])
                closing[acc] = closing.get(acc, 0.0) - line['balance']
                total += line['balance']
            if self.retained_earnings_account_id and closing:
                acc = self.retained_earnings_account_id
                closing[acc] = closing.get(acc, 0.0) + total
            closing_source = _('Preview (not posted)')
        accounts = sorted(set(before) | set(closing), key=lambda a: a.code or '')
        trial = [{
            'account': acc,
            'before': before.get(acc, 0.0),
            'closing': closing.get(acc, 0.0),
            'after': before.get(acc, 0.0) + closing.get(acc, 0.0),
        } for acc in accounts]
        return {
            'income': sorted(((a, -b) for a, b in income.items()), key=lambda x: x[0].code or ''),
            'expense': sorted(expense.items(), key=lambda x: x[0].code or ''),
            'total_income': -sum(income.values()),
            'total_expense': sum(expense.values()),
            'checks': [],  # filled by tbip_fiscal_check_list
            'closing_lines': [(r['account'], r['closing']) for r in trial if r['closing']],
            'closing_source': closing_source,
            'trial': trial,
            'trial_totals': {k: sum(r[k] for r in trial) for k in ('before', 'closing', 'after')},
        }


class AccountFiscalPeriod(models.Model):
    _name = "account.fiscal.period"
    _description = "Account Fiscal period"
    _inherit = ['mail.thread', 'mail.activity.mixin', 'fiscal.closing.mixin']
    _order = "date_from asc"
    _rec_name = "code"

    # ------------------------------------------------------------------
    # Existing fields (kept)
    # ------------------------------------------------------------------
    sequence = fields.Integer('Sequence', default=1)
    code = fields.Char('Code', tracking=True)
    special = fields.Boolean('Opening/Closing', tracking=True)
    date_from = fields.Date('From', required=True, tracking=True)
    date_to = fields.Date('To', required=True, tracking=True)
    fiscalyear_id = fields.Many2one('account.fiscal.year', 'Fiscal Year', tracking=True)
    company_id = fields.Many2one('res.company', string='Company', related='fiscalyear_id.company_id', store=True)
    state = fields.Selection(PERIOD_STATES, 'Period Status', default='draft', tracking=True)

    # ------------------------------------------------------------------
    # New fields
    # ------------------------------------------------------------------
    name = fields.Char(compute='_compute_name', store=True)
    entry_count = fields.Integer('Entries', compute='_compute_entry_counts')
    draft_entry_count = fields.Integer('Draft Entries', compute='_compute_entry_counts')
    soft_close_user_ids = fields.Many2many('res.users', 'fiscal_period_soft_close_user_rel',
        'period_id', 'user_id', string='Users Allowed when Soft-closed',
        help='Besides accounting administrators, these users can still post in this period while it is soft-closed.')
    soft_close_journal_ids = fields.Many2many('account.journal', 'fiscal_period_soft_close_journal_rel',
        'period_id', 'journal_id', string='Soft-close Journals',
        help='Leave empty to soft-close all journals. Otherwise only these journals are restricted.')
    audit_log_ids = fields.One2many('account.fiscal.audit.log', 'period_id', string='Audit Log')

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        for period in self:
            if not (period.date_from and period.date_to):
                period.name = period.code or False
            elif (period.date_from.year, period.date_from.month) == (period.date_to.year, period.date_to.month):
                period.name = period.date_from.strftime('%b %Y')
            else:
                period.name = '%s - %s' % (period.date_from.strftime('%b %Y'), period.date_to.strftime('%b %Y'))

    def _compute_entry_counts(self):
        Move = self.env['account.move']
        for period in self:
            if not (period.id and period.date_from and period.date_to):
                period.entry_count = period.draft_entry_count = 0
                continue
            company = period.company_id or self.env.company
            base = [('company_id', '=', company.id),
                    ('date', '>=', period.date_from), ('date', '<=', period.date_to)]
            period.entry_count = Move.search_count(base + [('state', '=', 'posted')])
            period.draft_entry_count = Move.search_count(base + [('state', '=', 'draft')])

    # ------------------------------------------------------------------
    # Existing helpers (kept unchanged)
    # ------------------------------------------------------------------
    def get_closest_open_date(self, dates):
        period = self.sudo().with_context(company_id=self.env.company.id).search([('date_from', '<=', dates), ('date_to', '>=', dates), ('special', '=', True), ('company_id', '=', self.env.company.id)], limit=1)
        if period:
            return dates
        else:
            period = self.sudo().with_context(company_id=self.env.company.id).search([('date_from', '>=', dates), ('special', '=', True), ('company_id', '=', self.env.company.id)], limit=1)
            if period:
                return period.date_from
            else:
                return dates

    def get_closest_open_by_period(self, dates):
        period = self.sudo().with_context(company_id=self.env.company.id).search([('date_from', '<=', dates), ('date_to', '>=', dates), ('special', '=', True), ('company_id', '=', self.env.company.id)], limit=1)
        if period:
            return {'date_from': period['date_from'], 'date_to': period['date_to']}
        else:
            period = self.sudo().with_context(company_id=self.env.company.id).search([('special', '=', True), ('company_id', '=', self.env.company.id)], order='date_from desc', limit=1)
            if period:
                return {'date_from': period['date_from'], 'date_to': period['date_to']}
            else:
                return False

    # ------------------------------------------------------------------
    # Posting rule used by account.move
    # ------------------------------------------------------------------
    def _user_can_post(self, journal=None):
        self.ensure_one()
        if self.state == 'open':
            return True
        if self.state == 'soft_close':
            if self.soft_close_journal_ids and journal and journal not in self.soft_close_journal_ids:
                return True
            return self.env.user.has_group('account.group_account_manager') \
                or self.env.user in self.soft_close_user_ids
        return False

    # ------------------------------------------------------------------
    # Close hook
    # ------------------------------------------------------------------
    def _assert_no_blocking(self):
        """Hook run before a period is closed; raise UserError to stop the close."""

    # ------------------------------------------------------------------
    # State actions (existing names kept: action_close_period / action_open_period)
    # ------------------------------------------------------------------
    def action_soft_close_period(self):
        _check_fiscal_manager(self.env)
        for rec in self:
            if rec.state not in ('open', 'draft'):
                continue
            rec.state = 'soft_close'
            rec._log_audit('soft_close')
        return True

    def action_close_period(self):
        _check_fiscal_manager(self.env)
        result = True
        for rec in self:
            if rec.state == 'done':
                continue
            if rec._needs_approval():
                result = rec._request_approval('close', self.env.context.get('fiscal_reason'))
                continue
            rec._assert_no_blocking()
            rec.state = 'done'
            rec._log_audit('close_period', reason=self.env.context.get('fiscal_reason'))
        return result

    def action_open_period(self):
        _check_fiscal_manager(self.env)
        if any(p.state == 'done' for p in self) and 'fiscal_reopen_reason' not in self.env.context:
            return self._open_reason_wizard('reopen_period', _('Reopen Period'))
        for rec in self:
            if rec.state == 'open':
                continue
            if rec.state == 'done':
                rec._action_reopen_period(self.env.context.get('fiscal_reopen_reason'))
            else:
                rec.state = 'open'
                rec._log_audit('open_period')
        return True

    def _action_reopen_period(self, reason):
        _check_fiscal_manager(self.env)
        for rec in self:
            if rec.state != 'done':
                continue
            if rec.fiscalyear_id.state == 'done':
                raise UserError(_('Fiscal year %s is closed. Reopen the fiscal year first.',
                                  rec.fiscalyear_id.display_name))
            if rec._needs_approval():
                rec._request_approval('reopen', reason)
                continue
            rec.state = 'open'
            rec._log_audit('reopen_period', reason=reason)
        return True

    def _approval_required(self):
        return self.fiscalyear_id.require_approval

    def _audit_values(self):
        return {'period_id': self.id, 'fiscalyear_id': self.fiscalyear_id.id, 'company_id': self.company_id.id}

    def _execute_approved_action(self, action, payload, reason):
        if action == 'close':
            return self.with_context(fiscal_reason=reason).action_close_period()
        if action == 'reopen':
            return self._action_reopen_period(reason)

    def action_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }