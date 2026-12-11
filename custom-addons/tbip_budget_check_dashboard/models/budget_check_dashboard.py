# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)

SEGMENT_FIELDS = ['segment%s' % i for i in range(1, 11)]

# res.company.control_level -> (budget.lines field, account.account field
# holding the same value). Mirrors the PO budget check in
# tbip_purchase_extension (purchase.order.line._compute_budget_balance).
CONTROL_LEVELS = {
    'group': ('account_chapter_id', 'chapter_group_id'),
    'sub_group': ('account_sub_chapter_id', 'account_chapter_id'),
    'account': ('account_id', False),
}
LEVEL_LABELS = {
    'group': 'Group',
    'sub_group': 'Sub Group',
    'account': 'Account',
}


class BudgetCheckDashboard(models.AbstractModel):
    _name = 'budget.check.dashboard'
    _description = 'Budget Availability Check Backend API'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _segment_map(self):
        """``{segment number: {'plan': plan, 'name': name}}`` for every analytic
        plan tagged as a segment in tbip_base."""
        segments = {}
        plans = self.env['account.analytic.plan'].sudo().search([('segments', '!=', False)])
        for plan in plans:
            number = plan.segment_number
            if not number or not 1 <= number <= 10:
                continue
            segments[number] = {
                'plan': plan,
                'name': plan.display_name or _('Segment %s') % number,
            }
        return dict(sorted(segments.items()))

    @api.model
    def _allowed_ids(self, number):
        """Segment values the user is restricted to, or an empty list."""
        field = 'allowed_segment%s_ids' % number
        user = self.env.user
        if field in user._fields:
            return getattr(user, field).ids
        return []

    @api.model
    def _control_level(self):
        level = self.env.company.control_level
        return level if level in CONTROL_LEVELS else 'account'

    @api.model
    def _segment_domain(self, segments, exact=False):
        """Match only the segments the user picked, the way Fetch Budget Line
        does on the procurement plan: a segment left as None is not filtered,
        so every budget line under the chosen segments comes back (e.g. all
        lines of an Organization, or of an Organization and Source of Fund).

        ``segments`` maps segment number (int or str from the client) to an
        analytic account id or False. ``exact``: a combination picked from the
        list, where a segment left empty must be empty on the line too.
        """
        domain = []
        for key, value in (segments or {}).items():
            try:
                number = int(key)
            except (TypeError, ValueError):
                continue
            if 1 <= number <= 10 and (value or exact):
                domain.append(('segment%s' % number, '=', value or False))
        return domain

    @api.model
    def _segment_key(self, line):
        return tuple(line['segment%s' % n].id or 0 for n in range(1, 11))

    @api.model
    def _segment_list(self, line, segment_map):
        return [{
            'number': number,
            'plan': spec['name'],
            'id': line['segment%s' % number].id,
            'name': line['segment%s' % number].display_name or '',
        } for number, spec in segment_map.items() if line['segment%s' % number]]

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------

    @api.model
    def get_filters(self):
        """Everything the scope controls need, in one call."""
        company = self.env.company
        segment_map = self._segment_map()
        Account = self.env['account.analytic.account']

        fiscal_years = self.env['account.fiscal.year'].search(
            [('company_id', '=', company.id)], order='date_from desc',
        )
        today = fields.Date.context_today(self)
        current = fiscal_years.filtered(
            lambda fy: fy.date_from and fy.date_to and fy.date_from <= today <= fy.date_to
        )

        segments = []
        for number, spec in segment_map.items():
            domain = [('plan_id', '=', spec['plan'].id), ('block_entries', '=', False)]
            allowed = self._allowed_ids(number)
            if allowed:
                domain.append(('id', 'in', allowed))
            accounts = Account.search(domain, order='complete_name')
            # Values with Block Entries set (e.g. a parent project) are left
            # out above, but budget lines can still use them: keep those.
            field = 'segment%s' % number
            used = self.env['budget.lines'].sudo()._read_group(
                [(field, '!=', False)], [field])
            extra = Account.browse([acc.id for (acc,) in used]) - accounts
            if allowed:
                extra = extra.filtered(lambda a: a.id in allowed)
            if extra:
                accounts = (accounts | extra).sorted('complete_name')
            segments.append({
                'number': number,
                'plan': spec['name'],
                'accounts': [{'id': a.id, 'name': a.display_name or ''} for a in accounts],
            })

        # Every chart-of-accounts code is selectable (a code with no budget
        # simply shows zero). Budget codes are often parent accounts, readable
        # only with show_parent_account, hence the context and sudo.
        DistLine = self.env['budget.distribution.t1.line'].with_context(show_parent_account=True)
        BudgetLine = self.env['budget.lines'].with_context(show_parent_account=True)
        codes = self.env['account.account'].with_context(show_parent_account=True).sudo().search(
            [('company_ids', 'in', company.ids)])

        level = self._control_level()
        return {
            'fiscal_years': [{'id': fy.id, 'name': fy.name or ''} for fy in fiscal_years],
            'default_fiscal_year_id': (current[:1].id or fiscal_years[:1].id) or False,
            'segments': segments,
            'budget_codes': sorted(
                [{'id': a.id, 'code': a.code or '', 'name': a.display_name or ''} for a in codes],
                key=lambda a: a['code'] or a['name'],
            ),
            'control_level': level,
            'control_level_label': _(LEVEL_LABELS[level]),
            'has_savings': 'savings_amount' in BudgetLine._fields,
            'has_revised': 'revised_distribution' in DistLine._fields,
            'company': company.display_name or '',
        }

    @api.model
    def fetch_balance(self, fiscal_year_id, segments=None, budget_code_id=False, exact=False):
        """Distributed, allocated and consumed budget of every combination
        under the chosen segments.

        Only the segments picked are matched (a Budget Code or any one
        segment is enough). When one combination matches, the client shows its full
        figures; when several match it lists them to pick from. The
        Budget Code, when given, is matched at the company's
        budget Control Level - the account itself, its Sub Group or its Group,
        the same way the PO budget check does. One row per combination (budget
        code at the control level + the line's segments).

        Distributed is the budget line's Distributed Budget (approved_amount);
        when no budget line exists yet the approved T1 distribution stands in.
        At Group and Sub Group level every budget line of the group computes
        practical, commitment and obligations for the whole group, so those are
        taken once per row rather than added up per line; distributed and
        allocated are added up.
        """
        # Budget codes are often parent accounts that the record rule hides
        # unless show_parent_account is set; the budget line amounts read the
        # account while computing, so the whole fetch runs with it.
        self = self.with_context(show_parent_account=True)
        fiscal_year = self.env['account.fiscal.year'].browse(fiscal_year_id).exists()
        if not fiscal_year:
            return {'error': _('Select a fiscal year.')}
        segments = segments or {}
        if not budget_code_id and not any(segments.values()):
            return {'error': _('Select a Budget Code or at least one segment.')}

        level = self._control_level()
        line_field, account_field = CONTROL_LEVELS[level]
        code = self.env['account.account'].sudo().browse(budget_code_id).exists() \
            if budget_code_id else self.env['account.account']
        if budget_code_id and not code:
            return {'error': _('The selected Budget Code no longer exists.')}
        if not code:
            # No Budget Code: every budget code of the chosen segments.
            target = code
            budget_code_domain = []
            dist_code_domain = []
        elif account_field:
            target = code[account_field]
            if not target:
                return {'error': _(
                    'The budget Control Level is %(level)s, but Budget Code %(code)s '
                    'has no %(level)s set.',
                    level=_(LEVEL_LABELS[level]), code=code.display_name,
                )}
            budget_code_domain = [(line_field, '=', target.id)]
            dist_code_domain = [('account_id.%s' % account_field, '=', target.id)]
        else:
            target = code
            budget_code_domain = [('account_id', '=', code.id)]
            dist_code_domain = [('account_id', '=', code.id)]

        segment_map = self._segment_map()
        seg_domain = self._segment_domain(segments, exact=exact)

        DistLine = self.env['budget.distribution.t1.line']
        BudgetLine = self.env['budget.lines']
        has_revised = 'revised_distribution' in DistLine._fields
        has_savings = 'savings_amount' in BudgetLine._fields

        dist_lines = DistLine.search([
            ('distribution_id.state', '=', 'approved'),
            # old revisions stay 'approved' but are archived
            ('distribution_id.active', '=', True),
            ('distribution_id.fiscal_year_id', '=', fiscal_year.id),
        ] + dist_code_domain + seg_domain)

        budget_lines = BudgetLine.search([
            ('budget_id.state', '=', 'approved'),
            ('budget_id.fiscal_year_id', '=', fiscal_year.id),
        ] + budget_code_domain + seg_domain)

        # One row per budget-controlled combination: the budget code at the
        # Control Level (the account, or its Sub Group / Group) plus the
        # segments of the line. Consumption is controlled per combination, so
        # each row carries its own practical, commitment and obligations.
        rows = {}

        def _controlled(line):
            account = line.sudo().account_id
            if not account_field:
                return account
            if line._name == 'budget.lines':
                return line.sudo()[line_field] or account[account_field]
            return account[account_field]

        def _row(line):
            account = _controlled(line)
            key = (account.id or 0,) + self._segment_key(line)
            row = rows.get(key)
            if row is None:
                row = rows[key] = {
                    'key': '-'.join(str(k) for k in key),
                    'account': {
                        'id': account.id or False,
                        'code': account.code or '',
                        'name': account.display_name or '',
                    },
                    'segments': self._segment_list(line, segment_map),
                    # What the client puts back in the filters when this
                    # combination is picked from the list.
                    'segment_ids': {str(n): line['segment%s' % n].id or False
                                    for n in range(1, 11)},
                    'pick_account_id': line.sudo().account_id.id or False,
                    'distributed': 0.0,
                    't1_distributed': 0.0,
                    'budget_distributed': 0.0,
                    'distributed_source': 'none',
                    'revised_distribution': 0.0,
                    'allocated': 0.0,
                    'savings': 0.0,
                    'practical': 0.0,
                    'commitment': 0.0,
                    'obligation': 0.0,
                    'distribution_lines': 0,
                    'budget_lines': 0,
                    '_consumption_taken': False,
                }
            return row

        for line in dist_lines:
            row = _row(line)
            row['t1_distributed'] += line.approved_budget or 0.0
            if has_revised:
                row['revised_distribution'] += line.revised_distribution or 0.0
            row['distribution_lines'] += 1

        consumption = {'practical': 0.0, 'commitment': 0.0, 'obligation': 0.0}
        for line in budget_lines:
            row = _row(line)
            # "Distributed Budget" on the budget form: copied from the T1
            # distribution by the allocation, or typed in on a budget made by
            # hand, so it is there even when no distribution line exists.
            row['budget_distributed'] += line.approved_amount or 0.0
            row['allocated'] += line.planned_amount or 0.0
            if has_savings:
                row['savings'] += line.savings_amount or 0.0
            row['budget_lines'] += 1
            # tbip_budget_control: encum is labelled Commitment, commit is
            # labelled Obligations. At Group / Sub Group level every line of
            # the group reports the whole group's spend for its combination,
            # so it is taken once per row.
            if level == 'account' or not row['_consumption_taken']:
                row['practical'] += line.practical_amount or 0.0
                row['commitment'] += line.encum or 0.0
                row['obligation'] += line.commit or 0.0
                row['_consumption_taken'] = True

        # Distributed follows the approved budget wherever the code has one,
        # matching the budget form; the T1 distribution only fills in for a
        # code that is distributed but not yet allocated.
        for row in rows.values():
            row.pop('_consumption_taken', None)
            row['consumed'] = row['practical'] + row['commitment'] + row['obligation']
            row['balance'] = row['allocated'] - row['consumed']
            if row['budget_lines']:
                row['distributed'] = row['budget_distributed']
                row['distributed_source'] = 'budget'
            elif row['distribution_lines']:
                row['distributed'] = row['t1_distributed']
                row['distributed_source'] = 'distribution'

        row_list = sorted(rows.values(), key=lambda r: (
            r['account']['code'] or r['account']['name'],
            [s['name'] for s in r['segments']]))
        for key in consumption:
            consumption[key] = sum(r[key] for r in row_list)
        totals = {k: sum(r[k] for r in row_list) for k in
                  ['distributed', 't1_distributed', 'revised_distribution', 'allocated', 'savings']}
        totals.update(consumption)
        totals['unallocated'] = totals['distributed'] - totals['allocated']
        totals['consumed'] = sum(consumption.values())
        totals['balance'] = totals['allocated'] - totals['consumed']
        totals['distribution_lines'] = len(dist_lines)
        totals['budget_lines'] = len(budget_lines)

        currency = self.env.company.currency_id
        return {
            'fiscal_year': {'id': fiscal_year.id, 'name': fiscal_year.name or ''},
            'control_level': level,
            'control_level_label': _(LEVEL_LABELS[level]),
            'target': {
                'name': target.display_name or '',
                'code': getattr(target, 'code', '') or '',
            },
            # Common segments shown above the table only when there is a
            # single combination; otherwise each row lists its own.
            'segments': row_list[0]['segments'] if len(row_list) == 1 else [],
            'rows': row_list,
            'totals': totals,
            'has_savings': has_savings,
            'has_revised': has_revised,
            'currency': {
                'symbol': currency.symbol or '',
                'position': currency.position or 'after',
                'decimals': currency.decimal_places,
            },
            'as_of': fields.Date.to_string(fields.Date.context_today(self)),
        }
