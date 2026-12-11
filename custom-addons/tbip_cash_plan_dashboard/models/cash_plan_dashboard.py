# -*- coding: utf-8 -*-
import calendar
from collections import defaultdict

from odoo import api, fields, models, _

# The dashboard reads approved plans only: they are the cash the year can
# count on. Drafts and pending plans are still being prepared.
STATE = 'approved'

PLAN_MODELS = {
    'annual': 'annual.cash.plan',
    'monthly': 'monthly.cash.plan',
}

MONTHS = 12
MONTH_FIELDS = ['month_%02d' % i for i in range(1, MONTHS + 1)]

REVENUE = 'revenue'
EXPENDITURE = 'expenditure'
KINDS = (REVENUE, EXPENDITURE)

QUARTERS = 4
MONTHS_PER_QUARTER = MONTHS // QUARTERS


class CashPlanDashboard(models.AbstractModel):
    _name = 'cash.plan.dashboard'
    _description = 'Treasury Cash Planning Dashboard'

    # ------------------------------------------------------------------
    # Reading the plans
    # ------------------------------------------------------------------

    @api.model
    def _plan_domain(self, fiscal_year, company, states):
        """Revenue and expenditure plans of the year — Tier 1, Tier 2 and
        public debt — in the given states."""
        return [
            ('company_id', '=', company.id),
            ('fiscal_year_id', '=', fiscal_year.id),
            ('plan_type', 'in', list(KINDS)),
            ('state', 'in', list(states)),
            '|', ('tier', 'in', ('tier1', 'tier2')), ('is_debt_plan', '=', True),
        ]

    @api.model
    def _plans(self, fiscal_year, company, plan_type):
        """The year's approved plans of one kind (annual or monthly)."""
        domain = self._plan_domain(fiscal_year, company, [STATE])
        return self.env[PLAN_MODELS[plan_type]].search(domain)

    @staticmethod
    def _month_position(plan, fiscal_year):
        """Where a monthly plan's calendar month falls in the fiscal year's
        twelve months, or None when the plan has no month."""
        if not plan.month_selection:
            return None
        start_month = fiscal_year.date_from.month if fiscal_year.date_from else 1
        return (int(plan.month_selection) - start_month) % 12

    @staticmethod
    def _plan_key(plan):
        """What makes an annual plan and its monthly plans the same plan."""
        return (plan.segment1.id, plan.plan_type, plan.tier or False, bool(plan.is_debt_plan))

    # ------------------------------------------------------------------
    # Link to the Tier I consolidation (FPDD FIN.P10.1 / P10.2.04)
    # ------------------------------------------------------------------

    @staticmethod
    def _needs_consolidation(plan):
        """Expenditure cash plans reach National Treasury through the Tier I
        consolidation; revenue and public debt plans come on their own."""
        return plan.plan_type == EXPENDITURE and not plan.is_debt_plan

    @api.model
    def _consolidations(self, fiscal_year, company):
        """The year's Tier I expenditure consolidations."""
        return self.env['consolidated.cash.plan'].search([
            ('company_id', '=', company.id),
            ('fiscal_year_id', '=', fiscal_year.id),
            ('plan_type', '=', EXPENDITURE),
        ])

    @api.model
    def _approved_expenditure_sources(self, fiscal_year, company):
        """The expenditure plans National Treasury approved: those folded into
        an approved consolidation. A plan archived by a later revision still
        counts until the revised one is consolidated and approved."""
        approved = self._consolidations(fiscal_year, company).filtered(
            lambda c: c.state == 'approved')
        return approved.with_context(active_test=False).source_plan_ids

    @api.model
    def _monthly_consolidation_status(self, fiscal_year, company):
        """{(ministry id, month position): state} of the year's Monthly
        Consolidated Cash Plans (expenditure, by ministry). Approved wins
        over pending, pending over draft."""
        rank = {'approved': 3, 'pending_approval': 2, 'draft': 1}
        status = {}
        for consolidation in self.env['monthly.consolidated.cash.plan'].search([
            ('company_id', '=', company.id),
            ('fiscal_year_id', '=', fiscal_year.id),
            ('plan_type', '=', EXPENDITURE),
            ('is_national', '=', False),
        ]):
            position = self._month_position(consolidation, fiscal_year)
            if position is None or not consolidation.segment1:
                continue
            key = (self._top(consolidation.segment1.sudo()).id, position)
            if rank.get(consolidation.state, 0) > rank.get(status.get(key), 0):
                status[key] = consolidation.state
        return status

    @staticmethod
    def _top(org):
        while org.parent_id:
            org = org.parent_id
        return org

    @api.model
    def _submission_status(self, fiscal_year, company, scope, plan_type='annual'):
        """One row per ministry or province expected to submit expenditure
        (the top organisation of any non-cancelled expenditure plan of the
        year), with its consolidation status, narrowed to the scope's
        ministry when an organisation is chosen. With the monthly plan type
        each row also carries its Monthly Consolidated Cash Plan status month
        by month."""
        plans = self.env['annual.cash.plan'].search([
            ('company_id', '=', company.id),
            ('fiscal_year_id', '=', fiscal_year.id),
            ('plan_type', '=', EXPENDITURE),
            ('is_debt_plan', '=', False),
            ('tier', 'in', ('tier1', 'tier2')),
            ('state', '!=', 'cancelled'),
        ])
        state_of = {}
        for consolidation in self._consolidations(fiscal_year, company):
            top = self._top(consolidation.segment1.sudo())
            # Approved wins over pending, pending over draft.
            rank = {'approved': 3, 'pending_approval': 2, 'draft': 1}.get(consolidation.state, 0)
            if rank > state_of.get(top.id, (0, ''))[0]:
                state_of[top.id] = (rank, consolidation.state)
        tops = self.env['account.analytic.account'].sudo()
        for plan in plans:
            tops |= self._top(plan.segment1.sudo())
        if scope:
            tops &= self._top(scope.sudo())
        status = {'approved': 'approved', 'pending_approval': 'pending', 'draft': 'draft'}
        rows = [{'id': top.id, 'name': top.name or '',
                 'status': status.get(state_of.get(top.id, (0, ''))[1], 'missing')}
                for top in tops.sorted(lambda t: t.name or '')]
        result = {
            'rows': rows,
            'included': sum(1 for row in rows if row['status'] == 'approved'),
            'expected': len(rows),
        }
        if plan_type == 'monthly':
            monthly = self._monthly_consolidation_status(fiscal_year, company)
            for row in rows:
                row['months'] = [status.get(monthly.get((row['id'], position)), 'missing')
                                 for position in range(MONTHS)]
            result['monthly_approved'] = sum(
                row['months'].count('approved') for row in rows)
            result['monthly_expected'] = len(rows) * MONTHS
        return result

    @api.model
    def _entries(self, fiscal_year, company, plan_type):
        """(line, kind, month position, amount) for every planned amount of
        the year's approved plans.

        Expenditure counts only for the plans National Treasury approved
        through the Tier I consolidation; revenue and public debt plans count
        once approved.

        Annual: the twelve month columns of the Annual Cash Plan lines.
        Monthly: the Monthly Cash Plan lines; a month no approved MCP covers
        for a plan (organisation, type, tier, debt) takes that annual plan's
        figure, so a month not planned monthly yet is not read as zero."""
        sources = self._approved_expenditure_sources(fiscal_year, company)
        source_keys = {self._plan_key(plan) for plan in sources}
        annual_plans = self._plans(fiscal_year, company, 'annual').filtered(
            lambda p: not self._needs_consolidation(p)) | sources
        entries = []
        if plan_type == 'monthly':
            # An expenditure MCP counts once its ministry's Monthly
            # Consolidated Cash Plan for the month is approved; until then
            # the month takes the annual figure.
            monthly_status = self._monthly_consolidation_status(fiscal_year, company)
            covered = defaultdict(set)
            for plan in self._plans(fiscal_year, company, 'monthly'):
                position = self._month_position(plan, fiscal_year)
                if position is None:
                    continue
                if self._needs_consolidation(plan) and (
                        self._plan_key(plan) not in source_keys
                        or monthly_status.get((self._top(plan.segment1.sudo()).id, position)) != 'approved'):
                    continue
                covered[self._plan_key(plan)].add(position)
                for line in plan.line_ids:
                    entries.append((line, plan.plan_type, position, line.planned_amount))
            for plan in annual_plans:
                missing = [p for p in range(MONTHS) if p not in covered[self._plan_key(plan)]]
                for line in plan.line_ids:
                    for position in missing:
                        entries.append((line, plan.plan_type, position, line[MONTH_FIELDS[position]]))
        else:
            for plan in annual_plans:
                for line in plan.line_ids:
                    for position, field in enumerate(MONTH_FIELDS):
                        entries.append((line, plan.plan_type, position, line[field]))
        return [entry for entry in entries if entry[3]]

    @api.model
    def _journal_balances(self, fiscal_year, company):
        """Cash in hand when the fiscal year starts, per organisation: the
        balance, the day before, of each bank and cash journal chosen in
        Settings > Treasury Cash Planning, under the journal's Segment 1
        (0 when it has none). None when no journal is chosen."""
        journals = company.cash_plan_dashboard_journal_ids.sudo()
        if not (journals and fiscal_year.date_from):
            return None
        balances = defaultdict(float)
        seen = set()
        for journal in journals:
            account = journal.default_account_id
            if not account or account.id in seen:
                continue
            seen.add(account.id)
            groups = self.env['account.move.line'].sudo()._read_group([
                ('account_id', '=', account.id),
                ('parent_state', '=', 'posted'),
                ('company_id', '=', company.id),
                ('date', '<', fiscal_year.date_from),
            ], [], ['balance:sum'])
            balances[journal.segment1.id or 0] += (groups[0][0] or 0.0) if groups else 0.0
        return balances

    @api.model
    def _facts(self, fiscal_year, company, plan_type, org_ids=None, include_debt=True):
        """The planned amounts as flat facts — organisation, kind, debt or
        not, month position, amount — filtered to the organisations asked
        for, with or without the public debt plans."""
        facts = []
        for line, kind, position, amount in self._entries(fiscal_year, company, plan_type):
            debt = bool(line.plan_id.is_debt_plan)
            if debt and not include_debt:
                continue
            org = line.segment1 or line.plan_id.segment1
            if org_ids is not None and org.id not in org_ids:
                continue
            facts.append({'org': org.id, 'debt': debt, 'kind': kind,
                          'pos': position, 'amount': amount})
        return facts

    # ------------------------------------------------------------------
    # Organisations
    # ------------------------------------------------------------------

    def _tier_type(self, org, kind):
        """The organisation's tier type for revenue or expenditure. Revenue
        reads the Revenue Tier Type where the database has one set, since an
        organisation can collect at a different tier than it spends."""
        if kind == REVENUE and 'revenue_tier_type_id' in org._fields and org.revenue_tier_type_id:
            return org.revenue_tier_type_id
        return org.tier_type_id

    def _tier_types(self, org):
        return self._tier_type(org, REVENUE) | self._tier_type(org, EXPENDITURE)

    def _org_chain(self, org_id, kind, cache):
        """The tiered organisations from the top down to this one, by the
        revenue or expenditure tier type. An organisation with no tier type
        (a department, division or office) is not a level of its own: its
        figures count in the nearest tiered organisation above it. The top
        organisation is always kept."""
        key = (org_id, kind)
        if key not in cache:
            chain = []
            org = self.env['account.analytic.account'].sudo().browse(org_id)
            while org:
                if not org.parent_id or self._tier_type(org, kind):
                    chain.append(org.id)
                org = org.parent_id
            cache[key] = list(reversed(chain))
        return cache[key]

    @api.model
    def _organisation_options(self):
        """Every top organisation (ministry or province) and every
        organisation beneath it, in tree order, for the Parent Organisation
        and Organisation filters. Each carries:
        - tiered, parent, depth: whether it has a tier type, its nearest
          tiered parent and its depth among the tiered ones; the Parent
          Organisation list shows the tiered ones only;
        - ancestor_ids, tree_depth: all its ancestors and its real depth;
          the Organisation list shows everything beneath the parent chosen,
          as on the Commitment & Obligation Dashboard.
        Narrowed to the user's allowed Segment 1 accounts when they have any."""
        Account = self.env['account.analytic.account']
        tops = Account.search([
            ('plan_id.segments', '=', 'segment1'),
            ('block_entries', '=', False),
            ('parent_id', '=', False),
        ], order='complete_name')
        allowed = set(getattr(self.env.user, 'allowed_segment1_ids', Account).ids)
        options = []
        for top in tops:
            if allowed and top.id not in allowed:
                continue
            options.append({'id': top.id, 'name': top.name or '', 'tiered': True,
                            'parent': False, 'depth': 0, 'ancestor_ids': [], 'tree_depth': 0})
            beneath = Account.search([
                ('id', 'child_of', top.id),
                ('id', '!=', top.id),
                ('block_entries', '=', False),
            ], order='complete_name')
            tiered = set(beneath.filtered(self._tier_types).ids)
            for org in beneath:
                if allowed and org.id not in allowed:
                    continue
                ancestors, depth, tiered_parent = [], 1, False
                parent = org.parent_id
                while parent:
                    ancestors.append(parent.id)
                    if parent.id in tiered:
                        depth += 1
                        tiered_parent = tiered_parent or parent.id
                    parent = parent.parent_id
                options.append({'id': org.id, 'name': org.name or '',
                                'tiered': org.id in tiered,
                                'parent': tiered_parent or top.id, 'depth': depth,
                                'ancestor_ids': ancestors, 'tree_depth': len(ancestors)})
        return options

    @api.model
    def _fiscal_year_options(self, company):
        """Fiscal years with an approved annual or monthly plan, newest first."""
        years = {}
        for model in PLAN_MODELS.values():
            for fiscal_year, _count in self.env[model]._read_group([
                ('company_id', '=', company.id),
                ('state', '=', STATE),
                ('fiscal_year_id', '!=', False),
            ], ['fiscal_year_id'], ['__count']):
                years[fiscal_year.id] = {
                    'id': fiscal_year.id,
                    'name': fiscal_year.name or '',
                    'date_from': fields.Date.to_string(fiscal_year.date_from) or '',
                }
        return sorted(years.values(), key=lambda year: year['date_from'], reverse=True)

    @api.model
    def _scope_org_ids(self, org_id):
        """The organisation and everything beneath it, or None for the nation."""
        if not org_id:
            return None
        return set(self.env['account.analytic.account'].sudo().search(
            [('id', 'child_of', org_id)]).ids)

    @api.model
    def _previous_fiscal_year(self, fiscal_year):
        return self.env['account.fiscal.year'].search([
            ('company_id', '=', fiscal_year.company_id.id),
            ('date_to', '<', fiscal_year.date_from),
        ], order='date_to desc', limit=1)

    # ------------------------------------------------------------------
    # Shaping the figures
    # ------------------------------------------------------------------

    @staticmethod
    def _period_positions(period_type, quarter, month):
        """The month positions the KPI cards cover: one month, one quarter or
        the whole year."""
        quarter = int(quarter or 0)
        month = int(month or 0)
        if period_type == 'month' and month:
            return [month - 1]
        if quarter:
            start = (quarter - 1) * MONTHS_PER_QUARTER
            return list(range(start, start + MONTHS_PER_QUARTER))
        return list(range(MONTHS))

    @staticmethod
    def _by_month(facts, kind):
        months = [0.0] * MONTHS
        for fact in facts:
            if fact['kind'] == kind:
                months[fact['pos']] += fact['amount']
        return months

    @staticmethod
    def _quarters(months):
        return [
            sum(months[q * MONTHS_PER_QUARTER:(q + 1) * MONTHS_PER_QUARTER])
            for q in range(QUARTERS)
        ]

    @classmethod
    def _block(cls, months):
        """A row's figures for the table: the year, its quarters and months."""
        return {'annual': sum(months), 'quarters': cls._quarters(months), 'months': list(months)}

    @staticmethod
    def _change_pct(current, previous):
        if not previous:
            return None
        return round((current - previous) / abs(previous) * 100, 1)

    def _row_for(self, org_id, kind, parent_id, cache):
        """The table row an organisation's figures belong to under the
        parent: the parent's next tiered level containing it, or the parent
        itself (its "HQ" row). Returns (row id, deeper), deeper telling that
        the figures sit below the row, so the row can be opened."""
        chain = self._org_chain(org_id, kind, cache)
        if not parent_id:
            return chain[0], len(chain) > 1
        if parent_id not in chain:
            # Under the parent but no tiered level between: the parent's own.
            return parent_id, False
        index = chain.index(parent_id)
        if index + 1 >= len(chain):
            return parent_id, False
        return chain[index + 1], index + 2 < len(chain)

    def _org_table(self, facts, parent_id):
        """One row per organisation at the next level under the parent (the
        top organisations for the nation), and an "HQ" row for the parent's
        own plans. Each row: revenue, expenditure and net by quarter and
        month, and the organisation type."""
        def _row():
            return {'revenue': [0.0] * MONTHS, 'expenditure': [0.0] * MONTHS,
                    'has': set(), 'deeper': False}

        rows = defaultdict(_row)
        cache = {}
        for fact in facts:
            row_id, deeper = self._row_for(fact['org'], fact['kind'], parent_id, cache)
            row = rows[row_id]
            row[fact['kind']][fact['pos']] += fact['amount']
            row['has'].add(fact['kind'])
            row['deeper'] = row['deeper'] or deeper

        orgs = self.env['account.analytic.account'].sudo().browse(list(rows))
        names = {org.id: org.name or '' for org in orgs}

        def _shape(row_id, row):
            revenue, expenditure = row['revenue'], row['expenditure']
            net = [revenue[i] - expenditure[i] for i in range(MONTHS)]
            has = row['has']
            own = row_id == parent_id
            return {
                'id': row_id,
                'name': names.get(row_id, '') + (_(' (HQ)') if own else ''),
                'own': own,
                'drill': row['deeper'] and not own,
                'org_type': ('both' if len(has) == 2 else next(iter(has)) if has else 'none'),
                'revenue': self._block(revenue),
                'expenditure': self._block(expenditure),
                'net': self._block(net),
            }

        result = [_shape(row_id, row) for row_id, row in rows.items()]
        # The parent's own row first, then the largest organisations.
        result.sort(key=lambda r: (not r['own'], -(r['revenue']['annual'] + r['expenditure']['annual'])))
        return result

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @api.model
    def get_filters(self):
        """Fiscal years with approved plans and the organisations."""
        company = self.env.company
        fiscal_years = self._fiscal_year_options(company)
        return {
            'fiscal_years': fiscal_years,
            'default_fiscal_year_id': fiscal_years[0]['id'] if fiscal_years else False,
            'organisations': self._organisation_options(),
            'company': company.display_name or '',
        }

    @api.model
    def get_dashboard(self, fiscal_year_id=False, plan_type='annual', period_type='quarter',
                      quarter=0, month=0, org_id=False, include_debt=True):
        fiscal_year = self.env['account.fiscal.year'].browse(fiscal_year_id).exists()
        if not fiscal_year:
            return {'error': _('Please select a Fiscal Year.')}
        company = self.env.company
        currency = company.currency_id
        org_ids = self._scope_org_ids(org_id)
        scope = self.env['account.analytic.account'].sudo().browse(org_id).exists()

        # FPDD FIN.P10: the forecast does not run while a consolidated cash
        # plan is still pending approval at Treasury.
        submissions = self._submission_status(fiscal_year, company, scope, plan_type)
        pending = [row['name'] for row in submissions['rows'] if row['status'] == 'pending']
        if pending:
            return {'error': _(
                "There are Cash Plans in Pending Approval at Treasury: %(orgs)s. "
                "Please approve all before running the Cash Flow Forecast Consolidation."
            ) % {'orgs': ', '.join(pending)}, 'pending': pending}
        if plan_type == 'monthly':
            start = fiscal_year.date_from.month if fiscal_year.date_from else 1
            pending = [
                '%s (%s)' % (row['name'], calendar.month_name[(start - 1 + position) % 12 + 1])
                for row in submissions['rows']
                for position, state in enumerate(row['months']) if state == 'pending'
            ]
            if pending:
                return {'error': _(
                    "There are Monthly Consolidated Cash Plans in Pending Approval at "
                    "Treasury: %(orgs)s. Please approve all before running the Cash "
                    "Flow Forecast Consolidation."
                ) % {'orgs': ', '.join(pending)}, 'pending': pending}

        facts = self._facts(fiscal_year, company, plan_type, org_ids, include_debt)
        if not facts:
            return {'error': _(
                "No approved %(type)s cash plans found for %(year)s in this selection."
            ) % {'type': _('monthly') if plan_type == 'monthly' else _('annual'),
                 'year': fiscal_year.name}}

        revenue = self._by_month(facts, REVENUE)
        expenditure = self._by_month(facts, EXPENDITURE)
        net = [revenue[i] - expenditure[i] for i in range(MONTHS)]

        # Opening cash: the Treasury journals of the organisations in scope;
        # for the nation, every chosen journal, with or without organisation.
        balances = self._journal_balances(fiscal_year, company)
        if balances is None:
            opening_fy, opening_source = 0.0, 'none'
        else:
            opening_fy = sum(amount for org, amount in balances.items()
                             if org_ids is None or org in org_ids)
            opening_source = 'organisation' if org_id else 'treasury'

        positions = self._period_positions(period_type, quarter, month)
        period_revenue = sum(revenue[p] for p in positions)
        period_expenditure = sum(expenditure[p] for p in positions)
        position_set = set(positions)
        debt_inflow = sum(f['amount'] for f in facts
                          if f['debt'] and f['kind'] == REVENUE and f['pos'] in position_set)
        debt_outflow = sum(f['amount'] for f in facts
                           if f['debt'] and f['kind'] == EXPENDITURE and f['pos'] in position_set)
        period_opening = opening_fy + sum(net[:positions[0]])
        period_closing = period_opening + period_revenue - period_expenditure

        previous = {'revenue': None, 'expenditure': None, 'net': None}
        previous_year = self._previous_fiscal_year(fiscal_year)
        if previous_year:
            prev_facts = self._facts(previous_year, company, plan_type, org_ids, include_debt)
            prev_revenue = sum(self._by_month(prev_facts, REVENUE)[p] for p in positions)
            prev_expenditure = sum(self._by_month(prev_facts, EXPENDITURE)[p] for p in positions)
            previous = {
                'revenue': self._change_pct(period_revenue, prev_revenue),
                'expenditure': self._change_pct(period_expenditure, prev_expenditure),
                'net': self._change_pct(period_revenue - period_expenditure,
                                        prev_revenue - prev_expenditure),
            }

        path = []
        if scope:
            orgs = self.env['account.analytic.account'].sudo().browse(
                self._org_chain(scope.id, EXPENDITURE, {}))
            path = [{'id': org.id, 'name': org.name or ''} for org in orgs]
            if path[-1]['id'] != scope.id:
                path.append({'id': scope.id, 'name': scope.name or ''})

        return {
            'fiscal_year': {'id': fiscal_year.id, 'name': fiscal_year.name or ''},
            'previous_year': previous_year.name if previous_year else '',
            'currency': {'symbol': currency.symbol or '', 'name': currency.name or '',
                         'decimals': currency.decimal_places},
            'positions': positions,
            'include_debt': bool(include_debt),
            'scope': {'id': scope.id, 'name': scope.name or ''} if scope else False,
            'path': path,
            'kpi': {
                'revenue': period_revenue,
                'expenditure': period_expenditure,
                'net': period_revenue - period_expenditure,
                'opening': period_opening,
                'closing': period_closing,
                # Included in revenue and expenditure above when include_debt.
                'debt_inflow': debt_inflow,
                'debt_outflow': debt_outflow,
                'opening_source': opening_source,
                'revenue_orgs': len({f['org'] for f in facts if f['kind'] == REVENUE}),
                'expenditure_orgs': len({f['org'] for f in facts if f['kind'] == EXPENDITURE}),
                'change': previous,
            },
            'org_rows': self._org_table(facts, scope.id if scope else False),
            'org_total': {
                'revenue': self._block(revenue),
                'expenditure': self._block(expenditure),
                'net': self._block(net),
            },
            'months': {'revenue': revenue, 'expenditure': expenditure, 'net': net},
            # Ministries and provinces expected to submit, and whether their
            # Tier I consolidation is approved (and so counted).
            'submissions': submissions,
        }
