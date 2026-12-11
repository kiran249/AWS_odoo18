import logging
from datetime import datetime, time

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_datetime

_logger = logging.getLogger(__name__)

AREAS = [
    ('bills', 'Outstanding (Open) Bills'),      # A
    ('projects', 'Open Projects'),              # B
    ('purchase', 'Open Purchase Orders'),       # C
    ('accounting', 'Other Accounting Checks'),
    ('fiscal_year', 'Fiscal Year Checks'),
]
SYSTEM_ACTIONS = [('block', 'Block'), ('warning', 'Warning')]
RESULTS = [
    ('ok', 'OK'),
    ('warning', 'Warning'),
    ('block', 'Blocking'),
    ('na', 'N/A'),
]
MAX_ITEMS = 2000  # detail rows kept per check (the count is always the real number)
VENDOR_BILL_TYPES = ('in_invoice', 'in_refund', 'in_receipt')
# Field that holds the organization of a document, per model. Records of a model that is
# not listed here (or without that field) are not affected by the Organizations filter.
# Projects: add 'project.project': '<field name>' here when the field is known.
ORG_FIELDS = {
    'account.move': 'segment1',
    'purchase.order': 'segment1',
}
# words that mean "not approved yet" in a project status
PENDING_WORDS = ('draft', 'pending', 'to approve', 'awaiting', 'submitted')


def dt_end(d):
    return fields.Datetime.to_string(datetime.combine(d, time.max).replace(microsecond=0))


def _is_pending(text):
    text = (text or '').lower().replace('_', ' ')
    return any(word in text for word in PENDING_WORDS)


def _org_values(rec):
    """Organization of a record, for the Organizations filter."""
    fname = ORG_FIELDS.get(rec._name)
    if fname and fname in rec._fields:
        return {'org_filterable': True, 'organization_id': rec[fname].id or False}
    return {'org_filterable': False, 'organization_id': False}


class ResUsers(models.Model):
    _inherit = 'res.users'

    fiscal_check_organization_ids = fields.Many2many(
        'account.analytic.account', 'fiscal_check_user_organization_rel', 'user_id', 'account_id',
        string='Closing Checklist Organizations',
        help='Organizations this user picked to look at in the closing checklist.')


class FiscalCheckBase(models.AbstractModel):
    """Base of the per-area check handlers."""
    _name = 'fiscal.check.base'
    _description = 'Fiscal Closing Checks - Base'

    _area = False  # one of AREAS, set by each handler

    def _checks(self):
        """Return the list of checks of the area, built with ``_spec``."""
        return []

    def _spec(self, code, name, action, recommended, scope=('period', 'year')):
        """Describe one check. Its logic is the method ``_issue_<code>``."""
        return {
            'area': self._area,
            'code': code,
            'name': name,
            'action': action,
            'recommended': recommended,
            'method': '_issue_%s' % code,
            'scope': scope,
        }

    def _na(self, note):
        return {'na': True, 'note': note}

    def _evaluate(self, check, target, company):
        """Run one check. Returns {'records': recordset, 'count': int, 'note': str, 'na': bool}."""
        try:
            with self.env.cr.savepoint():
                out = getattr(self, check['method'])(target, company, target.date_from, target.date_to)
        except Exception as e:  # one broken check must never break the whole checklist
            _logger.exception('Fiscal check %s failed', check['code'])
            return {'na': True, 'note': _('Check failed: %s', e)}
        return out if isinstance(out, dict) else {'records': out}


class AccountFiscalCheckResult(models.Model):
    _name = 'account.fiscal.check.result'
    _description = 'Fiscal Closing Checklist Result'
    _order = 'sequence, id'

    fiscalyear_id = fields.Many2one('account.fiscal.year', ondelete='cascade', index=True)
    period_id = fields.Many2one('account.fiscal.period', ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company')
    sequence = fields.Integer()
    area = fields.Selection(AREAS)
    code = fields.Char()
    name = fields.Char('Issue', required=True)
    action = fields.Selection(SYSTEM_ACTIONS, string='System Action')
    recommended_action = fields.Text('Recommended User Action',
        help='Standard text from the closing procedure. Click to change it; clear the text to restore the standard one.')
    recommended_edited = fields.Boolean(copy=False, help='A user changed the coded Recommended User Action.')
    count = fields.Integer()
    result = fields.Selection(RESULTS, required=True)
    note = fields.Char()
    item_ids = fields.One2many('account.fiscal.check.item', 'result_id', string='Items')
    item_count = fields.Integer(compute='_compute_item_count')
    # what the current user sees: the same as count / result unless Organizations are selected
    shown_count = fields.Integer('Shown Count', compute='_compute_shown')
    shown_result = fields.Selection(RESULTS, string='Shown Result', compute='_compute_shown')

    @api.depends('item_ids')
    def _compute_item_count(self):
        for res in self:
            res.item_count = len(res.sudo().item_ids)

    # ------------------------------------------------------------------
    # Organizations filter (display only)
    # ------------------------------------------------------------------
    @api.model
    def _user_organizations(self):
        """allowed_segment1_ids of the user (none when that field does not exist)."""
        user = self.env.user.sudo()
        return user.allowed_segment1_ids if 'allowed_segment1_ids' in user._fields \
            else self.env['account.analytic.account']

    @api.model
    def _allowed_organizations(self):
        """Organizations the user can pick: the ones allowed on the user (with their children).
        Without any, a FITD Director can pick every organization of the segment1 plan and
        anybody else none."""
        Account = self.env['account.analytic.account'].sudo()
        own = self._user_organizations()
        if own:
            domain = [('id', 'child_of' if Account._parent_name in Account._fields else 'in', own.ids)]
        elif self.env.user.has_group('tbip_fiscal_year.group_fitd_director'):
            Plan = self.env['account.analytic.plan'].sudo()
            plan = Plan.search([('segments', '=', 'segment1')], limit=1) if 'segments' in Plan._fields else Plan
            domain = [('plan_id', '=', plan.id)] if plan else []
        else:
            return Account
        if 'block_entries' in Account._fields:
            domain.append(('block_entries', '=', False))
        return Account.search(domain)

    @api.model
    def _selected_organizations(self):
        """What the user picked in the Organizations field, limited to the allowed ones."""
        return self.env.user.sudo().fiscal_check_organization_ids & self._allowed_organizations()

    @api.model
    def _org_scope(self):
        """What the user may look at in the checklist, as (allowed, organizations):
        (True, orgs)  only the documents of these organizations (and their children)
        (True, none)  everything: a FITD Director with nothing picked and no allowed organizations
        (False, none) not allowed: nothing picked, no allowed organizations, not a FITD Director"""
        picked = self._selected_organizations()
        if picked:
            return True, picked
        if self._user_organizations():  # nothing picked: all the organizations allowed on the user
            allowed = self._allowed_organizations()
            return bool(allowed), allowed
        return self.env.user.has_group('tbip_fiscal_year.group_fitd_director'), picked

    @api.model
    def _org_item_domain(self, scope=None):
        """Domain on the items for what the user may look at ([] = everything).
        Items that cannot be tied to an organization are always kept."""
        allowed, orgs = scope or self._org_scope()
        if not allowed:
            return [('id', '=', 0)]
        if not orgs:
            return []
        operator = 'child_of' if orgs._parent_name in orgs._fields else 'in'
        return ['|', ('org_filterable', '=', False), ('organization_id', operator, orgs.ids)]

    @api.model
    def _summary_text(self, results, last_run):
        """Header line of the Checklist tab: how many checks are blocking / warning, for what
        the user sees."""
        if not last_run:
            return False
        if not self._org_scope()[0]:
            return _('No organization is allowed on your user, so there are no results to show.')
        return _('Last run: %(date)s - %(block)s blocking, %(warn)s warnings',
                 date=format_datetime(self.env, last_run),
                 block=len(results.filtered(lambda r: r.shown_result == 'block')),
                 warn=len(results.filtered(lambda r: r.shown_result == 'warning')))

    @api.depends('count', 'result', 'item_ids.organization_id', 'item_ids.org_filterable')
    @api.depends_context('uid')
    def _compute_shown(self):
        scope = self._org_scope()
        allowed, orgs = scope
        domain = self._org_item_domain(scope)
        Item = self.env['account.fiscal.check.item'].sudo()
        for res in self:
            if not allowed:
                res.shown_count, res.shown_result = 0, 'na'
                continue
            shown = res.count
            # results without records (or more records than stored) cannot be filtered
            if orgs and res.result != 'na' and res.count and Item.search_count([('result_id', '=', res.id)]) == res.count:
                shown = Item.search_count([('result_id', '=', res.id)] + domain)
            res.shown_count = shown
            res.shown_result = 'na' if res.result == 'na' else (res.action if shown else 'ok')

    # ------------------------------------------------------------------
    # Recommended User Action: coded text first, a user can change it
    # ------------------------------------------------------------------
    def _coded_recommended(self):
        """The Recommended User Action written in the code for this row's check."""
        self.ensure_one()
        for handler_name in self._check_handlers():
            if handler_name in self.env:
                for check in self.env[handler_name]._checks():
                    if check['code'] == self.code:
                        return check['recommended']
        return False

    def write(self, vals):
        if 'recommended_action' in vals and not self.env.context.get('fiscal_check_engine'):
            text = (vals['recommended_action'] or '').strip()
            if not text:  # cleared: back to the coded text
                for res in self:
                    super(AccountFiscalCheckResult, res).write(dict(
                        vals, recommended_action=res._coded_recommended(), recommended_edited=False))
                return True
            vals = dict(vals, recommended_action=text, recommended_edited=True)
        return super().write(vals)

    def action_show_records(self):
        self.ensure_one()
        scope = self._org_scope()
        if not scope[0]:
            raise AccessError(_('No organization is allowed on your user.'))
        action = self.env['ir.actions.act_window']._for_xml_id('tbip_fiscal_year.action_fiscal_check_item')
        action.update(name=self.name, context={},
                      domain=[('result_id', '=', self.id)] + self._org_item_domain(scope))
        return action

    def action_send_instruction(self):
        """Open the closing instruction of the year (draft is reused, else a new one is created)."""
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group('tbip_fiscal_year.group_fiscal_year')):
            raise AccessError(_('Only Fiscal Year Managers can perform this action.'))
        if self.code != 'closing_instruction' or not self.fiscalyear_id:
            raise UserError(_('There is no instruction to send for this check.'))
        Instruction = self.env['fiscal.closing.instruction']
        instruction = Instruction.search([
            ('fiscalyear_id', '=', self.fiscalyear_id.id), ('state', '=', 'draft')], limit=1)
        if not instruction:
            instruction = Instruction.with_context(default_fiscalyear_id=self.fiscalyear_id.id).create({
                'fiscalyear_id': self.fiscalyear_id.id,
            })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send Closing Instruction'),
            'res_model': 'fiscal.closing.instruction',
            'res_id': instruction.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }

    # ------------------------------------------------------------------
    # Engine
    # ------------------------------------------------------------------
    @api.model
    def _check_handlers(self):
        """Handlers in display order (same order as the closing procedure).
        Another module adds an area by extending this list."""
        return ['fiscal.check.bills', 'fiscal.check.projects', 'fiscal.check.purchase',
                'fiscal.check.accounting', 'fiscal.check.year']

    @api.model
    def _run_checklist(self, target):
        """Run all checks for a fiscal year or a period and store the result."""
        is_year = target._name == 'account.fiscal.year'
        scope = 'year' if is_year else 'period'
        key = 'fiscalyear_id' if is_year else 'period_id'
        company = target.company_id or self.env.company
        year = target if is_year else target.fiscalyear_id
        Result = self.sudo()
        Item = self.env['account.fiscal.check.item'].sudo()

        old = Result.search([(key, '=', target.id)])
        # texts typed by users stay when the checklist is run again
        edited = {r.code: r.recommended_action for r in old if r.recommended_edited and r.recommended_action}
        old.unlink()  # items go with them (cascade)
        sequence = 0
        for handler_name in self._check_handlers():
            if handler_name not in self.env:
                continue
            handler = self.env[handler_name].sudo().with_company(company)
            for check in handler._checks():
                if scope not in check['scope']:
                    continue
                sequence += 1
                out = handler._evaluate(check, target, company)
                records = out.get('records')
                count = out['count'] if 'count' in out else (len(records) if records else 0)
                if out.get('na'):
                    result = 'na'
                else:
                    result = check['action'] if count else 'ok'
                res = Result.create({
                    key: target.id,
                    'company_id': company.id,
                    'sequence': sequence,
                    'area': check['area'],
                    'code': check['code'],
                    'name': check['name'],
                    'action': check['action'],
                    'recommended_action': edited.get(check['code'], check['recommended']),
                    'recommended_edited': check['code'] in edited,
                    'count': count,
                    'result': result,
                    'note': out.get('note') or False,
                })
                if records:
                    Item.create([{
                        'result_id': res.id,
                        'period_id': target.id if not is_year else False,
                        'fiscalyear_id': year.id,
                        'target_name': target.display_name,
                        'scope': scope,
                        'company_id': company.id,
                        'sequence': sequence,
                        'area': check['area'],
                        'name': check['name'],
                        'action': check['action'],
                        'res_model': rec._name,
                        'res_id': rec.id,
                        'record_name': rec.display_name,
                        **_org_values(rec),
                    } for rec in records[:MAX_ITEMS]])
        target.sudo().checklist_last_run = fields.Datetime.now()
        return True


class AccountFiscalCheckItem(models.Model):
    """One open record found by a check, with the user who has to act on it."""
    _name = 'account.fiscal.check.item'
    _description = 'Fiscal Closing Checklist Item'
    _order = 'target_name, sequence, id'

    result_id = fields.Many2one('account.fiscal.check.result', required=True, ondelete='cascade', index=True)
    period_id = fields.Many2one('account.fiscal.period', ondelete='cascade', index=True)
    fiscalyear_id = fields.Many2one('account.fiscal.year', ondelete='cascade', index=True)
    target_name = fields.Char('Period / Year')
    scope = fields.Selection([('period', 'Period'), ('year', 'Fiscal Year')])
    company_id = fields.Many2one('res.company', index=True)
    sequence = fields.Integer()
    area = fields.Selection(AREAS)
    name = fields.Char('Issue', required=True)
    action = fields.Selection(SYSTEM_ACTIONS, string='System Action')
    recommended_action = fields.Text('Recommended User Action', related='result_id.recommended_action')
    res_model = fields.Char()
    res_id = fields.Integer()
    record_name = fields.Char('Record')
    # for the Organizations filter: organization of the record, False when it has none or
    # when its model is not in ORG_FIELDS (then org_filterable is False and it is always shown)
    organization_id = fields.Many2one('account.analytic.account', string='Organization', index=True)
    org_filterable = fields.Boolean()

    def action_open_record(self):
        self.ensure_one()
        if not self.env[self.res_model].browse(self.res_id).exists():
            raise UserError(_('This record no longer exists. Run the checklist again.'))
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.res_model,
            'res_id': self.res_id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }


# ======================================================================
# Area handlers - one small class per area. To add an area (Fixed Assets,
# Revenue, Bank/Cash ...): add a class like these, add it to _check_handlers()
# and to AREAS. Nothing else changes.
# ======================================================================


class FiscalCheckBills(models.AbstractModel):
    """A. Outstanding (open) bills."""
    _name = 'fiscal.check.bills'
    _inherit = 'fiscal.check.base'
    _description = 'Fiscal Closing Checks - Bills'

    _area = 'bills'

    def _checks(self):
        pay = _('Pay the bills that are due, or confirm the payment is scheduled for the next period.')
        return [
            self._spec('bill_not_posted', _('Bill not posted'), 'block',
                       _('Post all unposted bills')),
            self._spec('bill_on_hold', _('Bill is on hold'), 'warning', pay),
            self._spec('bill_not_paid', _('Bill not paid'), 'warning', pay),
            self._spec('tax_journal_not_posted', _('Tax Journal in respect of paid bill is not Posted'), 'block',
                       _('Review and post the tax journal for the period.')),
        ]

    def _bills(self, company, d2, d1=None, **extra):
        domain = [
            ('company_id', '=', company.id),
            ('move_type', 'in', VENDOR_BILL_TYPES),
            ('date', '<=', d2),
        ]
        if d1:
            domain.append(('date', '>=', d1))

        for field, value in extra.items():
            if isinstance(value, (list, tuple)):
                domain.append((field, 'in', value))
            else:
                domain.append((field, '=', value))

        return self.env['account.move'].sudo().search(domain)

    def _issue_bill_not_posted(self, target, company, d1, d2):
        return self._bills(
            company,
            d2,
            d1,
            state=['draft', 'pending_approval'],
        )

    def _issue_bill_on_hold(self, target, company, d1, d2):
        # open at the end of the period, whatever the bill date
        return self._bills(company, d2, state='posted', payment_state='blocked')

    def _issue_bill_not_paid(self, target, company, d1, d2):
        bills = self._bills(company, d2, state='posted')
        return bills.filtered(lambda b: b.move_type != 'in_refund'
                              and b.payment_state in ('not_paid', 'partial')
                              and b.invoice_date_due and b.invoice_date_due <= d2)

    def _issue_tax_journal_not_posted(self, target, company, d1, d2):
        """Draft journal entries of the period that carry taxes, including the
        cash-basis tax entries that are generated when a bill is paid."""
        return self.env['account.move'].sudo().search([
            ('company_id', '=', company.id), ('move_type', '=', 'entry'), ('state', 'in', ('draft','pending_approval','approved')),
            ('date', '>=', d1), ('date', '<=', d2),
            '|', ('tax_cash_basis_origin_move_id', '!=', False), ('line_ids.tax_line_id', '!=', False),
        ])

class FiscalCheckPurchase(models.AbstractModel):
    """C. Open purchase orders."""
    _name = 'fiscal.check.purchase'
    _inherit = 'fiscal.check.base'
    _description = 'Fiscal Closing Checks - Purchase Orders'

    _area = 'purchase'

    def _checks(self):
        return [
            self._spec('po_pending_approval', _('Purchase orders pending approval'), 'warning',
                       _('Approve or reject pending POs. Cancel POs that are no longer needed.')),
            self._spec('bill_not_on_contract', _('Bill Balance is not reflected on contract module'), 'block',
                       _('Post the bills that are not posted')),
            self._spec('grn_not_done', _('GRN not done'), 'warning',
                       _('Confirm the goods were received, or that delivery is expected in the next period.')),
        ]

    def _purchase_missing(self):
        if 'purchase.order' not in self.env:
            return self._na(_('Purchase app is not installed.'))

    def _issue_po_pending_approval(self, target, company, d1, d2):
        return self._purchase_missing() or self.env['purchase.order'].sudo().search([
            ('company_id', '=', company.id), ('state', 'in', ('to approve','draft','pending_approval')),
            ('date_order', '<=', dt_end(d2)),
        ])

    def _issue_bill_not_posted(self, target, company, d1, d2):
        """Find draft vendor bills linked to purchase orders or contracts that are not posted."""
        return self._purchase_missing() or self.env['account.move'].sudo().search([
            ('company_id', '=', company.id),
            ('move_type', 'in', ('in_invoice', 'in_refund')),
            ('state', 'in', ('draft','pending_approval')),
            ('date', '<=', d2),
            '|',
            ('invoice_line_ids.purchase_line_id', '!=', False),
            ('contract_id', '!=', False),
        ])

    def _issue_grn_not_done(self, target, company, d1, d2):
        """Confirmed POs with goods (not services) still not fully received."""
        missing = self._purchase_missing()
        if missing:
            return missing
        lines = self.env['purchase.order.line'].sudo().search([
            ('company_id', '=', company.id), ('order_id.state', 'in', ('purchase', 'done')),
            ('display_type', '=', False), ('product_id.type', '=', 'consu'),
            ('date_planned', '<=', dt_end(d2)),
        ])
        return lines.filtered(lambda l: l.qty_received < l.product_qty - 1e-6).order_id

    def _issue_unbilled_vs_commitment(self, target, company, d1, d2):
        """Needs a source for the commitment balance, which standard Odoo does not have."""
        missing = self._purchase_missing()
        if missing:
            return missing
        lines = self.env['purchase.order.line'].sudo().search([
            ('company_id', '=', company.id), ('order_id.state', 'in', ('purchase', 'done')),
            ('display_type', '=', False), ('order_id.date_order', '<=', dt_end(d2)),
        ])
        unbilled = sum(l.price_subtotal / l.product_qty * (l.product_qty - l.qty_invoiced)
                       for l in lines if l.product_qty and l.product_qty > l.qty_invoiced)
        return self._na(_('Unbilled PO: %s. The commitment balance source is not defined yet, '
                          'so the two cannot be compared.', company.currency_id.format(unbilled)))


class FiscalCheckProjects(models.AbstractModel):
    """B. Open projects."""
    _name = 'fiscal.check.projects'
    _inherit = 'fiscal.check.base'
    _description = 'Fiscal Closing Checks - Projects'

    _area = 'projects'


    def _checks(self):
        return [
            self._spec(
                'project_pending',
                _('Project is Draft/Pending Approval'),
                'block',
                _('Approve the project, or cancel it if it is no longer needed.')
            ),
        ]

    def _issue_project_pending(self, target, company, d1, d2):
        if 'project.project' not in self.env:
            return self._na(_('Project app is not installed.'))

        return self.env['project.project'].sudo().search([
            ('company_id', 'in', (False, company.id)),
            ('state', 'in', ['draft', 'pending_approval']),
            ('create_date', '<=', dt_end(d2)),
        ])


# class FiscalCheckAccounting(models.AbstractModel):
#     """General accounting checks (period and year)."""
#     _name = 'fiscal.check.accounting'
#     _inherit = 'fiscal.check.base'
#     _description = 'Fiscal Closing Checks - Accounting'

#     _area = 'accounting'

#     def _checks(self):
#         return [
#             self._spec('draft_customer_invoices', _('Draft customer invoices and credit notes'), 'block',
#                        _('Post or cancel the draft customer invoices and credit notes.')),
#             self._spec('unposted_entries', _('Other unposted journal entries'), 'block',
#                        _('Review and post or cancel the draft journal entries.')),
#             self._spec('unreconciled_bank_lines', _('Unreconciled bank statement lines'), 'block',
#                        _('Reconcile the bank statement lines.')),
#             self._spec('unbalanced_ledger', _('Unbalanced ledger'), 'block',
#                        _('Find and correct the entries that do not balance.')),
#         ]

#     def _moves(self, company, d1, d2):
#         return [('company_id', '=', company.id), ('date', '>=', d1), ('date', '<=', d2)]

#     def _issue_draft_customer_invoices(self, target, company, d1, d2):
#         return self.env['account.move'].sudo().search(self._moves(company, d1, d2) + [
#             ('state', '=', 'draft'), ('move_type', 'in', ('out_invoice', 'out_refund', 'out_receipt'))])

#     def _issue_unposted_entries(self, target, company, d1, d2):
#         # tax journals are listed under Bills
#         return self.env['account.move'].sudo().search(self._moves(company, d1, d2) + [
#             ('state', '=', 'draft'), ('move_type', '=', 'entry'),
#             ('tax_cash_basis_origin_move_id', '=', False), '!', ('line_ids.tax_line_id', '!=', False)])

#     def _issue_unreconciled_bank_lines(self, target, company, d1, d2):
#         return self.env['account.bank.statement.line'].sudo().search([
#             ('company_id', '=', company.id), ('date', '>=', d1), ('date', '<=', d2),
#             ('is_reconciled', '=', False)])

#     def _issue_unbalanced_ledger(self, target, company, d1, d2):
#         debit, credit = self.env['account.move.line'].sudo()._read_group(
#             self._moves(company, d1, d2) + [('parent_state', '=', 'posted')],
#             aggregates=['debit:sum', 'credit:sum'])[0]
#         diff = (debit or 0.0) - (credit or 0.0)
#         if company.currency_id.is_zero(diff):
#             return {'count': 0}
#         return {'count': 1, 'note': _('Debit - Credit = %s', company.currency_id.format(diff))}


class FiscalCheckYear(models.AbstractModel):
    """Checks about the fiscal year itself (year only)."""
    _name = 'fiscal.check.year'
    _inherit = 'fiscal.check.base'
    _description = 'Fiscal Closing Checks - Fiscal Year'

    _area = 'fiscal_year'

    def _checks(self):
        year = ('year',)
        return [
            self._spec('closing_instruction', _('Closing instruction'), 'warning',
                       _('Send the closing instruction of all transaction modules to the '
                         'Ordonators and Heads of Finance of all organizations, 30 days before the close.'), year),
            self._spec('periods_not_closed', _('Periods not closed yet'), 'warning',
                       _('Review the periods. Closing the year closes them.'), year),
            self._spec('earlier_open', _('Earlier fiscal years still open'), 'block',
                       _('Close the earlier fiscal years first.'), year),
            self._spec('later_closed', _('Later fiscal years already closed'), 'block',
                       _('Reopen the later fiscal years first.'), year),
            self._spec('settings_missing', _('Closing settings missing'), 'block',
                       _('Set the retained earnings account and the closing journal.'), year),
        ]

    def _issue_closing_instruction(self, target, company, d1, d2):
        """Done once a closing instruction was sent from the checklist (it can be sent again)."""
        last = self.env['account.fiscal.audit.log'].sudo().search([
            ('fiscalyear_id', '=', target.id), ('action', '=', 'instruction_sent')], limit=1)
        if not last:
            return {'count': 1, 'note': _('No closing instruction sent yet.')}
        return {'count': 0, 'note': _('Sent on %(date)s by %(user)s. %(details)s',
                                      date=format_datetime(self.env, last.date), user=last.user_id.name,
                                      details=last.details or '')}

    def _issue_periods_not_closed(self, target, company, d1, d2):
        return target.period_ids.filtered(lambda p: p.state != 'done')

    def _issue_earlier_open(self, target, company, d1, d2):
        return self.env['account.fiscal.year'].sudo().search([
            ('company_id', '=', company.id), ('date_to', '<', d1), ('state', '!=', 'done')])

    def _issue_later_closed(self, target, company, d1, d2):
        return self.env['account.fiscal.year'].sudo().search([
            ('company_id', '=', company.id), ('date_from', '>', d2), ('state', '=', 'done')])

    def _issue_settings_missing(self, target, company, d1, d2):
        missing = []
        if not target.retained_earnings_account_id:
            missing.append(_('retained earnings account'))
        if not target.closing_journal_id:
            missing.append(_('closing journal'))
        return {'count': len(missing), 'note': _('Missing: %s', ', '.join(missing)) if missing else False}