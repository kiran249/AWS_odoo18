import json
import calendar
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
from collections import defaultdict
from datetime import date
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
from markupsafe import Markup
from odoo.tools.misc import formatLang





class AnnualCashPlan(models.Model):
    _name = 'annual.cash.plan'
    _description = 'Annual Cash Plan'
    _inherit = ['mail.thread', 'auth.document.mixin']
    _order = 'name desc'
    _TRACKED_LINE_FIELDS = [f'month_{i:02d}' for i in range(1, 13)]


    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        tracking=True,
        translate=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    active = fields.Boolean(default=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)


    plan_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Plan Type', required=True, tracking=True)

    is_debt_plan = fields.Boolean(
        string='Debt Servicing Plan',
        default=False,
        tracking=True,
    )

    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', tracking=True)

    value_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure')
    ], string='Type', tracking=True)
    
    version = fields.Char(
        string='Version',
        default='1.0',
        readonly=True,
        tracking=True,
    )

    base_name = fields.Char(
        string='Base Reference',
        copy=False,
    )

    parent_revision_id = fields.Many2one(
        'annual.cash.plan',
        string='Previous Plan',
        readonly=True,
        copy=False,
    )

    revision_ids = fields.One2many(
        'annual.cash.plan',
        'parent_revision_id',
        string='Revisions',
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1',
        required=True,
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )


    line_ids = fields.One2many(
        'annual.cash.plan.line',
        'plan_id',
        string='Cash Plan Lines',
    )


    planning_method = fields.Selection([
        ('manual',             'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year',      'Trend-Based'),
        ('commitment',         'Commitment-Based'),
        ('auto_populate',      'Commitment Based'),
        ('coa',                'Configurable at COA Level'),
    ], string='Planning Method',
        compute='_compute_planning_method',
        store=False,
        help='Shows how the monthly cash amounts will be planned. '
        'The method is automatically selected based on the plan type and system settings.',)

    planning_trend_years = fields.Integer(
        string='Trend Years',
        compute='_compute_planning_method',   # same depends, computed together
        store=False,
        help='Shows how many previous fiscal years are used when the Trend-Based '
         'planning method is selected. For example, 3 means the system uses '
         'the previous 3 available fiscal years to calculate the average.',
    )

    previous_year_percentage = fields.Float(
        string='Growth Rate',
        digits=(5, 2),
        help='Percentage increase to apply over the previous year\'s actuals. '
         'E.g. 10 means the plan will be 10% higher than last year.',
    )

    is_revision = fields.Boolean(
        compute='_compute_is_revision',
        store=False,
        help='Shows whether this Cash Plan is a revision of an earlier Cash Plan. '
         'It is Yes when this plan was created from a previous plan.',
    )

    monthly_plan_count = fields.Integer(
        string='Monthly Plans',
        compute='_compute_monthly_plan_count',
        store=False,
        help='Shows the number of Monthly Cash Plans created from this Annual Cash Plan.',
    )


    # debt management 

    debt_scope = fields.Selection([
        ('domestic', 'Domestic Debt'),
        ('external', 'External Debt'),
        ('both', 'Both'),
    ], string='Debt Scope')


    # Treasury submission
    submitted_to_treasury = fields.Boolean(default=False, readonly=True)
    treasury_submission_date = fields.Datetime(readonly=True)

    # Arrears
    has_arrears = fields.Boolean(string='Includes Prior Year Arrears')
    arrears_amount = fields.Monetary(string='Arrears Amount',help='Shows the total amount of payments or obligations carried forward from previous years. ')
    arrears_justification = fields.Text(string='Arrears Justification', translate=True)

    allowed_account_ids = fields.Many2many(
        'account.account',
        compute='_compute_allowed_account_ids',
        string='Budget Distribution Accounts',
        help='Accounts of the Budget Distribution of this spending unit: the '
             'only accounts a line can use.',
    )
    source_distribution_id = fields.Many2one(
        'budget.distribution.t1',
        string='Source Budget Distribution',
        readonly=True,
        copy=False,
        tracking=True,
        help='The Budget Distribution (T1) this plan\'s lines were fetched from.',
    )

    estimated_revenue = fields.Monetary(
        string='Revenue Budget Allocation',
        compute='_compute_estimated_figures',
        help='Revenue budget allocated to this organization in the approved '
         'Budget T1/T2 Distribution (own scope). A budget figure, not cash '
         'collected.',
    )
    estimated_expenditure = fields.Monetary(
        string='Expenditure Budget Allocation',
        compute='_compute_estimated_figures',
        help='Expenditure budget allocated to this organization in the approved '
         'Budget T1/T2 Distribution (own scope). A budget figure, not actual '
         'or cash expenditure.',
    )
    budget_reporting_org_id = fields.Many2one(
        'account.analytic.account',
        string='Reporting Organization',
        compute='_compute_estimated_figures',
        help='The organization whose revenue and expenditure are compared: the '
         'plan\'s own organization. A Tier 1 plan reads its own budget lines '
         'only; each Tier 2 plan reads its own and its units\'.',
    )
    estimated_revenue_consolidated = fields.Monetary(
        string='Estimated Revenue',
        compute='_compute_estimated_figures',
        help='Revenue budget allocated to the plan\'s own organization (and, on '
         'a Tier 2 plan, its units), each distribution line counted once.',
    )
    estimated_expenditure_consolidated = fields.Monetary(
        string='Estimated Expenditure',
        compute='_compute_estimated_figures',
        help='Expenditure budget allocated to the plan\'s own organization (and, '
         'on a Tier 2 plan, its units), each distribution line counted once.',
    )
    show_budget_reference = fields.Boolean(
        compute='_compute_show_budget_reference',
        help='The Estimated Revenue & Expenditure section is shown only for '
             'organizations marked Include in Technical Revenue Budget.',
    )
    budget_reference_status = fields.Selection([
        ('available', 'Available'),
        ('incomplete', 'Fiscal year or organization not set'),
        ('no_distribution', 'No approved budget distribution'),
        ('no_lines', 'No budget lines for this organization'),
    ], string='Budget Reference Status', compute='_compute_estimated_figures',
        help='Whether the estimated revenue and expenditure shown on this '
             'plan could be read from an approved Budget T1/T2 Distribution.')
    has_revenue_budget = fields.Boolean(compute='_compute_estimated_figures')
    has_expenditure_budget = fields.Boolean(compute='_compute_estimated_figures')
    budget_reference_message = fields.Char(
        compute='_compute_estimated_figures',
    )
    budget_reference_distribution_ids = fields.Many2many(
        'budget.distribution.t1',
        string='Budget Distributions Used',
        compute='_compute_estimated_figures',
    )
    budget_reference_line_ids = fields.Many2many(
        'budget.distribution.t1.line',
        compute='_compute_estimated_figures',
    )
    total_planned_cash = fields.Monetary(
        string='Total Planned Cash',
        compute='_compute_total_planned_cash',
        help='Total cash requirements planned in this document.',
    )
    variance_amount = fields.Monetary(
        string='Variance (Surplus / Financing Gap)',
        compute='_compute_variance_amount',
        help='Estimated Revenue - Estimated Expenditure of the plan\'s own '
         'organization (with its units on a Tier 2 plan), both budget '
         'allocations. Positive means a surplus; negative means a financing gap.',
    )

    summary_line_ids = fields.One2many(
        'annual.cash.plan.summary', 'plan_id',
        string='Variance Summary',
        compute='_compute_summary_line_ids',
        store=True
    )

    locked_month_count = fields.Integer(
        string='Locked Months',
        compute='_compute_locked_month_count',
        store=False,
        help='Shows how many months from the beginning of the fiscal year are already covered '
         'by existing Monthly Cash Plans. These months cannot be changed or redistributed. ',
    )
    quarter_groups_json = fields.Char(
        compute='_compute_quarter_groups_json',
        store=False,
        help='Groups the 12 fiscal-year months into four quarters and shows the month columns '
         'belonging to each quarter. Each quarter contains 3 fiscal-year months.',
    )

    @api.depends('line_ids.month_01', 'line_ids.month_02', 'line_ids.month_03', 
                 'line_ids.month_04', 'line_ids.month_05', 'line_ids.month_06',
                 'line_ids.month_07', 'line_ids.month_08', 'line_ids.month_09',
                 'line_ids.month_10', 'line_ids.month_11', 'line_ids.month_12',
                 'line_ids.account_chapter_id',
                 'fiscal_year_id', 'segment1', 'plan_type')
    def _compute_summary_line_ids(self):
        for rec in self:
            if not rec.fiscal_year_id or not rec.segment1:
                rec.summary_line_ids = [(5, 0, 0)]
                continue
            grouped_data = {}

            def add_amounts(line, category):
                key = (
                    *(getattr(line, f'segment{i}').id if getattr(line, f'segment{i}') else False for i in range(1, 11)),
                    line.account_id.id if line.account_id else False,
                    line.account_chapter_id.id if line.account_chapter_id else False,
                )
                if key not in grouped_data:
                    grouped_data[key] = {'rev': [0.0]*12, 'exp': [0.0]*12, 'rev_budget': 0.0, 'exp_budget': 0.0}
                
                grouped_data[key][f'{category}_budget'] += line.approved_budget
                for i in range(12):
                    grouped_data[key][category][i] += getattr(line, f'month_{i+1:02d}')

            if rec.plan_type == 'revenue':
                for line in rec.line_ids:
                    add_amounts(line, 'rev')
            else:
                rev_plans = self.env['annual.cash.plan'].search([
                    ('plan_type', '=', 'revenue'),
                    ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                    ('segment1', '=', rec.segment1.id),
                    ('state', '=', 'approved')
                ])
                for plan in rev_plans:
                    for line in plan.line_ids:
                        add_amounts(line, 'rev')
            
            if rec.plan_type == 'expenditure':
                for line in rec.line_ids:
                    add_amounts(line, 'exp')
            else:
                exp_plans = self.env['annual.cash.plan'].search([
                    ('plan_type', '=', 'expenditure'),
                    ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                    ('segment1', '=', rec.segment1.id),
                    ('state', '=', 'approved')
                ])
                for plan in exp_plans:
                    for line in plan.line_ids:
                        add_amounts(line, 'exp')

            commands = [(5, 0, 0)]
            
            for key, data in grouped_data.items():
                common_segments = {f'segment{i}': key[i-1] for i in range(1, 11)}
                common_segments['account_id'] = key[10]
                common_segments['account_chapter_id'] = key[11]
                
                rev_vals = {'summary_type': 'revenue', 'approved_budget': data['rev_budget'], **common_segments}
                for i in range(12): rev_vals[f'month_{i+1:02d}'] = data['rev'][i]
                commands.append((0, 0, rev_vals))
                
                exp_vals = {'summary_type': 'expenditure', 'approved_budget': data['exp_budget'], **common_segments}
                for i in range(12): exp_vals[f'month_{i+1:02d}'] = data['exp'][i]
                commands.append((0, 0, exp_vals))
                
                var_vals = {'summary_type': 'variance', 'approved_budget': data['rev_budget'] - data['exp_budget'], **common_segments}
                for i in range(12): var_vals[f'month_{i+1:02d}'] = data['rev'][i] - data['exp'][i]
                commands.append((0, 0, var_vals))
                
            rec.summary_line_ids = commands

    def action_compute_summary(self):
        for rec in self:
            rec._compute_summary_line_ids()

    @api.depends('fiscal_year_id')
    def _compute_quarter_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            if not fy or not fy.date_from:
                rec.quarter_groups_json = '[]'
                continue

            start = fy.date_from
            groups = []
            
            for q in range(1, 5):
                m_start = (q - 1) * 3 + 1
                m_end = q * 3
                
                start_month_num = ((start.month - 1 + m_start - 1) % 12) + 1
                year_offset = (start.month - 1 + m_start - 1) // 12
                yr = start.year + year_offset
                
                end_month_num = ((start.month - 1 + m_end - 1) % 12) + 1
                end_year_offset = (start.month - 1 + m_end - 1) // 12
                end_yr = start.year + end_year_offset
                
                if yr == end_yr:
                    label = f"Q{q} {yr}"
                else:
                    label = f"Q{q} {yr}-{end_yr}"
                
                q_months = [f"month_{i:02d}" for i in range(m_start, m_end + 1)]
                q_months.append(f"quarter_{q}_total")
                groups.append({
                    "label": label,
                    "columns": q_months
                })
            
            rec.quarter_groups_json = json.dumps(groups)

    left_col_count = fields.Integer(
        compute='_compute_left_col_count',
        store=False,
        help='Shows the number of columns that appear before the monthly cash plan columns. '
    )

    @api.depends('company_id', 'is_debt_plan')
    def _compute_left_col_count(self):
        for rec in self:
            # sequence + account_chapter_id + account_id + approved_budget
            base_columns = 4

            if rec.is_debt_plan:
                # For debt plans, only segment1 is visible.
                visible_segments = 1
            else:
                company_plans = rec.company_id.allowed_analytic_plan_ids

                mapped_plans = self.env['account.analytic.plan'].search([
                    ('segments', 'in', [f'segment{i}' for i in range(1, 11)])
                ])

                visible_segments = len(company_plans & mapped_plans)

            rec.left_col_count = base_columns + visible_segments

    @api.depends('company_id')
    def _compute_left_col_count_org(self):
        for rec in self:
            # sequence (1) + account_id (1) + approved_budget (1) = 3
            # plus the number of visible segments for this company
            company_plans = rec.company_id.allowed_analytic_plan_ids
            # We must only count plans that are actually mapped to a segment1..10 field
            mapped_plans = self.env['account.analytic.plan'].search([
                ('segments', 'in', [f'segment{i}' for i in range(1, 11)])
            ])
            visible_segments = len(company_plans & mapped_plans)
            
            # If there's a record selector checkbox, we'd add 1, but typical editable="bottom" doesn't have it.
            # Handle (1) + Segments + Sub Group (1) + Account (1) + Approved Budget (1)
            rec.left_col_count = 4 + visible_segments

    def _get_locked_month_count(self):
        """
        Returns how many FY-relative months (from the start) already have
        a non-cancelled Monthly Cash Plan. Revision-agnostic — keyed on
        FY/segment/plan_type/tier/company, not on source_annual_plan_id,
        so it stays correct across annual plan revisions.
        """
        self.ensure_one()
        if not (self.fiscal_year_id and self.segment1 and self.plan_type):
            return 0
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1',       '=', self.segment1.id),
            ('plan_type',      '=', self.plan_type),
            ('is_debt_plan',   '=', self.is_debt_plan),
            ('company_id',     '=', self.company_id.id),
            ('state',          '!=', 'cancelled'),
        ]
        if not self.is_debt_plan:
            domain.append(('tier', '=', self.tier))
        existing = self.env['monthly.cash.plan'].search(domain)
        fy_start_month = self.fiscal_year_id.date_from.month if self.fiscal_year_id.date_from else 1
        indices = []
        for mcp in existing:
            idx = mcp.month_index
            if not idx and mcp.month_selection:
                cal_month = int(mcp.month_selection)
                idx = ((cal_month - fy_start_month) % 12) + 1
            if idx and 1 <= idx <= 12:
                indices.append(idx)
        return max(indices, default=0)

    @api.depends('fiscal_year_id', 'segment1', 'plan_type', 'tier', 'is_debt_plan', 'company_id')
    def _compute_locked_month_count(self):
        for rec in self:
            rec.locked_month_count = rec._get_locked_month_count()

    @staticmethod
    def _plan_line_key(line):
        """Ceiling type, account and segments 1-10: how an annual line and a
        monthly line are matched."""
        return (line.budget_ceiling_type_id.id, line.account_id.id) + tuple(
            line[f'segment{i}'].id for i in range(1, 11))

    def _locked_month_amounts(self):
        """What the existing Monthly Cash Plans planned for the locked months.

        Returns (locked, planned, months_with_plan): ``planned`` maps a line key
        to {fiscal-year month: planned amount}; ``months_with_plan`` lists the
        locked months that have a Monthly Cash Plan. Same plans as
        _get_locked_month_count. A locked month whose plan has no line for a
        key was planned at 0 for it; a locked month with no plan at all keeps
        what the annual plan holds.
        """
        self.ensure_one()
        locked = self._get_locked_month_count()
        planned = defaultdict(lambda: defaultdict(float))
        months_with_plan = set()
        if not locked:
            return 0, planned, months_with_plan
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1',       '=', self.segment1.id),
            ('plan_type',      '=', self.plan_type),
            ('is_debt_plan',   '=', self.is_debt_plan),
            ('company_id',     '=', self.company_id.id),
            ('state',          '!=', 'cancelled'),
        ]
        if not self.is_debt_plan:
            domain.append(('tier', '=', self.tier))
        fy_start_month = self.fiscal_year_id.date_from.month if self.fiscal_year_id.date_from else 1
        for mcp in self.env['monthly.cash.plan'].search(domain):
            idx = mcp.month_index
            if not idx and mcp.month_selection:
                cal_month = int(mcp.month_selection)
                idx = ((cal_month - fy_start_month) % 12) + 1
            if idx and 1 <= idx <= locked:
                months_with_plan.add(idx)
                for mline in mcp.line_ids:
                    planned[self._plan_line_key(mline)][idx] += mline.planned_amount
        return locked, planned, months_with_plan

    def _locked_month_values(self, line, locked, planned, months_with_plan, current=None):
        """{'month_XX': amount} for the locked months of one annual line: the
        Monthly Cash Plan's amount where the month has a plan, otherwise the
        annual line's current amount (``current`` for a line being created)."""
        amounts = planned.get(self._plan_line_key(line), {})
        vals = {}
        for idx in range(1, locked + 1):
            name = f'month_{idx:02d}'
            if idx in months_with_plan:
                vals[name] = amounts.get(idx, 0.0)
            else:
                vals[name] = (current or {}).get(name, line[name] if line.id else 0.0)
        return vals


    # @api.depends('plan_type', 'is_debt_plan')
    # def _compute_planning_method(self):
    #     ICP = self.env['ir.config_parameter'].sudo()

    #     method_revenue      = ICP.get_param('annual_cash_plan.planning_method_revenue',      'manual')
    #     method_expenditure  = ICP.get_param('annual_cash_plan.planning_method_expenditure',  'manual')
    #     method_debt         = ICP.get_param('annual_cash_plan.planning_method_debt',          'manual')

    #     years_revenue      = int(ICP.get_param('annual_cash_plan.planning_trend_years_revenue',      3))
    #     years_expenditure  = int(ICP.get_param('annual_cash_plan.planning_trend_years_expenditure',  3))

    #     for rec in self:
    #         if rec.is_debt_plan:
    #             rec.planning_method     = method_debt
    #             rec.planning_trend_years = 0          # debt has no trend option
    #         elif rec.plan_type == 'revenue':
    #             rec.planning_method      = method_revenue
    #             rec.planning_trend_years = years_revenue
    #         else:  # expenditure
    #             rec.planning_method      = method_expenditure
    #             rec.planning_trend_years = years_expenditure
    @api.depends('plan_type', 'is_debt_plan', 'segment1')
    def _compute_planning_method(self):
        for rec in self:
            org = rec.segment1
            if not org:
                # Fallback if no organization selected yet
                rec.planning_method      = 'equal_distribution'
                rec.planning_trend_years = 1
                continue

            if rec.is_debt_plan:
                rec.planning_method      = org.acp_planning_method_debt or 'auto_populate'
                rec.planning_trend_years = 0  # debt has no trend option
            else:
                # Revenue and expenditure: each line carries its account's method.
                rec.planning_method      = 'coa'
                rec.planning_trend_years = 1
    
    
    @api.constrains('tier', 'plan_type', 'is_debt_plan')
    def _check_tier_required(self):
        for rec in self:
            if not rec.is_debt_plan and not rec.tier:
                raise ValidationError(_("Tier is required for Revenue and Expenditure plans."))

    can_distribute = fields.Boolean(compute='_compute_line_actions')
    can_fetch_commitment = fields.Boolean(compute='_compute_line_actions')

    @api.depends('planning_method', 'plan_type', 'line_ids', 'line_ids.planning_method',
                 'source_distribution_id')
    def _compute_line_actions(self):
        """Same rules as distribute_data and fetch_from_commitments: a button
        is offered only when it has lines to work on. Distribute Data also
        waits for Fetch from Budget (which sets source_distribution_id)."""
        for rec in self:
            method = rec.planning_method
            line_methods = set(rec.line_ids.mapped('planning_method'))
            if not rec.source_distribution_id:
                rec.can_distribute = False
            elif method in ('equal_distribution', 'previous_year'):
                rec.can_distribute = bool(rec.line_ids)
            elif method == 'coa':
                rec.can_distribute = bool(line_methods & {'equal_distribution', 'previous_year', False})
            else:
                rec.can_distribute = False
            if rec.plan_type != 'expenditure' or not rec.line_ids:
                rec.can_fetch_commitment = False
            elif method == 'coa':
                rec.can_fetch_commitment = 'commitment' in line_methods
            else:
                rec.can_fetch_commitment = method in ('commitment', 'auto_populate')

    @api.constrains('segment1', 'is_debt_plan')
    def _check_debt_organisation(self):
        for rec in self:
            if not rec.is_debt_plan and rec.segment1.is_debt:
                raise ValidationError(_(
                    "%s is a debt organisation: it is planned on the Public Debt "
                    "Cash Plans only, not on Tier 1 / Tier 2 Annual Cash Plans."
                ) % rec.segment1.display_name)

    @api.depends('fiscal_year_id')
    def _compute_monthly_plan_count(self):
        MCP = self.env['monthly.cash.plan']
        for rec in self:
            rec.monthly_plan_count = MCP.search_count([
                ('source_annual_plan_id', '=', rec.id),
            ])
    
    def action_view_monthly_plans(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Monthly Cash Plans'),
            'res_model': 'monthly.cash.plan',
            'view_mode': 'list,form',
            'domain': [('source_annual_plan_id', '=', self.id)],
            'context': {
                'default_source_annual_plan_id': self.id,
                'default_plan_type': self.plan_type,
                'default_tier': self.tier,
            },
        }

    # ── Budget allocation reference ──────────────────────────────────────
    # A revenue forecast shows the expenditure budget and an expenditure plan
    # the revenue budget, both read from the approved Budget T1/T2
    # Distribution so they are there before the other plan is prepared.
    # Revenue and expenditure are read independently for the plan's own
    # organization; they are never paired by account.

    _BUDGET_REFERENCE_KEY_FIELDS = tuple(f'segment{i}' for i in range(1, 11)) + ('account_id',)

    def _budget_reference_distributions(self):
        """Approved, current distributions this plan's organization falls
        under, nearest organization first and latest first, so that a line
        repeated in another distribution is taken from the one closest to it.

        Tier 1 reads its own organization's distribution. Tier 2 and debt
        plans read their parents' — budget is distributed at the parent level.
        """
        self.ensure_one()
        Analytic = self.env['account.analytic.account']
        distributions = self.env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
            ('x_active', '=', True),
        ])
        if self.tier == 'tier1' and not self.is_debt_plan:
            distributions = distributions.filtered(
                lambda d: d.segment1 == self.segment1
            )
        else:
            ancestors = Analytic.search([('id', 'parent_of', self.segment1.id)])
            distributions = distributions.filtered(
                lambda d: d.segment1 in ancestors and d.segment1 != self.segment1
            )

        def depth(org):
            return len(Analytic.search([('id', 'parent_of', org.id)]))

        return distributions.sorted(lambda d: (-depth(d.segment1), -d.id))

    def _budget_reference_lines(self, distributions, line_type, organizations):
        """Distribution lines of one side of the budget for these
        organizations, each budget line counted once across distributions."""
        lines = self.env['budget.distribution.t1.line']
        seen_keys = set()
        for distribution in distributions:
            dist_lines = distribution.distribution_line_ids.filtered(
                lambda l: l.line_type == line_type and l.segment1 in organizations
            )
            dist_keys = set()
            for line in dist_lines:
                key = tuple(line[f].id for f in self._BUDGET_REFERENCE_KEY_FIELDS)
                if key in seen_keys:
                    continue
                dist_keys.add(key)
                lines |= line
            seen_keys |= dist_keys
        return lines

    @staticmethod
    def _budget_reference_amount(lines):
        # revised_distribution — not approved_budget — is the current budget:
        # it is net of advances already spent and carries any approved Budget
        # Adjustment. Same figure fetch_from_budget writes onto the lines.
        return sum(lines.mapped('revised_distribution'))

    @api.depends('fiscal_year_id', 'segment1', 'company_id', 'tier', 'is_debt_plan', 'plan_type')
    def _compute_estimated_figures(self):
        Analytic = self.env['account.analytic.account']
        Line = self.env['budget.distribution.t1.line']
        for rec in self:
            rec.estimated_revenue = 0.0
            rec.estimated_expenditure = 0.0
            rec.estimated_revenue_consolidated = 0.0
            rec.estimated_expenditure_consolidated = 0.0
            rec.budget_reporting_org_id = False
            rec.budget_reference_distribution_ids = False
            rec.budget_reference_line_ids = Line
            rec.has_revenue_budget = False
            rec.has_expenditure_budget = False

            if not rec.fiscal_year_id or not rec.segment1:
                rec.budget_reference_status = 'incomplete'
                rec.budget_reference_message = _(
                    "Set the fiscal year and organization to see the estimated "
                    "revenue and expenditure."
                )
                continue

            # Budget distribution lines legitimately carry parent ("view")
            # accounts, so the reads must be able to see them.
            reader = rec.with_context(show_parent_account=True)
            distributions = reader._budget_reference_distributions()
            if not distributions:
                rec.budget_reference_status = 'no_distribution'
                rec.budget_reference_message = _(
                    "No approved Budget T1/T2 Distribution covers %(org)s for "
                    "fiscal year %(fy)s yet, so no estimated revenue or "
                    "expenditure is available."
                ) % {'org': rec.segment1.display_name, 'fy': rec.fiscal_year_id.name}
                continue

            # Each plan compares its own budget: the organization itself on a
            # Tier 1 or debt plan, the organization and its units on Tier 2 —
            # the scope its lines are fetched with. A Tier 1 plan does not add
            # up its Tier 2 organizations; they show on their own plans.
            rec.budget_reporting_org_id = rec.segment1
            subtree = Analytic.search([('id', 'child_of', rec.segment1.id)])
            own = subtree if (rec.tier == 'tier2' and not rec.is_debt_plan) else rec.segment1

            rev_all = reader._budget_reference_lines(distributions, 'income', own)
            exp_all = reader._budget_reference_lines(distributions, 'expense', own)

            rec.estimated_revenue = rec._budget_reference_amount(rev_all)
            rec.estimated_expenditure = rec._budget_reference_amount(exp_all)
            rec.estimated_revenue_consolidated = rec.estimated_revenue
            rec.estimated_expenditure_consolidated = rec.estimated_expenditure

            # Each side is reported on its own: a side with no lines reads
            # "not distributed", never a silent zero.
            rec.has_revenue_budget = bool(rev_all)
            rec.has_expenditure_budget = bool(exp_all)
            reference_lines = rev_all | exp_all
            rec.budget_reference_line_ids = reference_lines.ids
            rec.budget_reference_distribution_ids = reference_lines.mapped('distribution_id').ids
            if reference_lines:
                rec.budget_reference_status = 'available'
                rec.budget_reference_message = False
            else:
                rec.budget_reference_status = 'no_lines'
                rec.budget_reference_message = _(
                    "The approved Budget T1/T2 Distribution has no revenue or "
                    "expenditure lines for %(org)s."
                ) % {'org': rec.segment1.display_name}

    @api.depends('segment1', 'is_debt_plan')
    def _compute_show_budget_reference(self):
        for rec in self:
            rec.show_budget_reference = bool(
                not rec.is_debt_plan
                and rec.segment1.sudo().include_in_technical_revenue_budget
            )

    def action_view_budget_reference_lines(self):
        """The distribution lines behind the budget reference, to reconcile it."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Estimated Revenue and Expenditure'),
            'res_model': 'budget.distribution.t1.line',
            'view_mode': 'list',
            'views': [(self.env.ref(
                'tbip_cash_management.view_budget_reference_line_list').id, 'list')],
            'domain': [('id', 'in', self.budget_reference_line_ids.ids)],
            'context': {
                'show_parent_account': True,
                'group_by': ['line_type', 'segment1'],
                'create': False, 'edit': False, 'delete': False,
            },
        }

    @api.depends('line_ids.total_months')
    def _compute_total_planned_cash(self):
        for rec in self:
            rec.total_planned_cash = sum(rec.line_ids.mapped('total_months'))

    @api.depends('estimated_revenue_consolidated', 'estimated_expenditure_consolidated')
    def _compute_variance_amount(self):
        for rec in self:
            # Budget surplus or financing gap at the reporting level: expected
            # inflow against budgeted spending, read from the same distribution.
            rec.variance_amount = (
                rec.estimated_revenue_consolidated
                - rec.estimated_expenditure_consolidated
            )


    @api.depends('parent_revision_id')
    def _compute_is_revision(self):
        for rec in self:
            rec.is_revision = bool(rec.parent_revision_id)
    
    #_sql_constraints = [
	#    (
	#        'unique_plan_per_year_org',
	#        'UNIQUE(company_id, fiscal_year_id, segment1, tier)',
	#        'A Cash Plan for this Fiscal Year and Organization already exists.',
	#    ),
	#]
    
    @api.onchange('is_debt_plan')
    def _onchange_is_debt_plan(self):
        if self.is_debt_plan:
            # Set current fiscal year automatically
            today = fields.Date.context_today(self)
            fiscal_year = self.env['account.fiscal.year'].search([
                ('date_from', '<=', today),
                ('date_to', '>=', today),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
            if fiscal_year:
                self.fiscal_year_id = fiscal_year

            # Set segment1 to the debt department analytic account
            debt_segment = self.env['account.analytic.account'].search([
                ('is_debt', '=', True),
                ('plan_id.segments', '=', 'segment1'),
            ], limit=1)
            if debt_segment:
                self.segment1 = debt_segment
        else:
            # Clear if toggled back
            self.fiscal_year_id = False
            self.segment1 = False

 
    # ─────────────────────────────────────────────
    # Computes
    # ─────────────────────────────────────────────
    # @api.depends('tier')
    # def _compute_segment1_domain(self):
    #     for rec in self:
    #         domain = [
    #             ('block_entries', '=', False),
    #             ('plan_id.segments', '=', 'segment1'),
    #         ]
    #         if rec.tier == 'tier1':
    #             domain.append(('tier_type_id.tier', '=', '1'))
    #         elif rec.tier == 'tier2':
    #             domain.append(('tier_type_id.tier', '=', '2'))
    #         rec.segment1_domain = json.dumps(domain)


    @api.depends('tier', 'plan_type', 'is_debt_plan')
    def _compute_segment1_domain(self):
        for rec in self:
            if rec.is_debt_plan:
                # Only show analytic accounts marked as debt department
                domain = [
                    ('is_debt', '=', True),
                    ('plan_id.segments', '=', 'segment1'),
                    ('tier_type_id.tier', '=', '2'),
                ]
            else:
                # The debt department is planned on the Public Debt plans only.
                domain = [
                    ('block_entries', '=', False),
                    ('plan_id.segments', '=', 'segment1'),
                    ('is_debt', '=', False),
                ]
                tier_field = (
                    'revenue_tier_type_id.tier'
                    if rec.plan_type == 'revenue'
                    else 'tier_type_id.tier'
                )
                if rec.tier == 'tier1':
                    domain.append((tier_field, '=', '1'))
                elif rec.tier == 'tier2':
                    if rec.plan_type == 'revenue':
                        domain.append((tier_field, '!=', '1'))
                    else:
                        domain.append((tier_field, '=', '2'))
            rec.segment1_domain = json.dumps(domain)



    # @api.constrains('company_id', 'fiscal_year_id', 'segment1', 'tier', 'parent_revision_id')
    # def _check_unique_plan_per_year_org(self):
    #     for rec in self:

    #         if rec.parent_revision_id:
    #             continue

    #         domain = [
    #             ('id', '!=', rec.id),
    #             ('company_id', '=', rec.company_id.id),
    #             ('fiscal_year_id', '=', rec.fiscal_year_id.id),
    #             ('segment1', '=', rec.segment1.id),
    #             ('tier', '=', rec.tier),
    #             ('parent_revision_id', '=', False),
    #         ]

    #         existing = self.search(domain, limit=1)

    #         if existing:
    #             raise ValidationError(_(
    #                 'A Cash Plan for this Fiscal Year and Organization already exists.'
    #             ))

    @api.constrains('company_id', 'fiscal_year_id', 'segment1', 'tier', 'plan_type', 'is_debt_plan')
    def _check_unique_plan_per_year_org(self):
        for rec in self:
            domain = [
                ('id',             '!=', rec.id),
                ('company_id',     '=',  rec.company_id.id),
                ('fiscal_year_id', '=',  rec.fiscal_year_id.id),
                ('segment1',       '=',  rec.segment1.id),
                ('plan_type',      '=',  rec.plan_type),
                ('is_debt_plan',   '=',  rec.is_debt_plan),
            ]
            if not rec.is_debt_plan:
                domain.append(('tier', '=', rec.tier))

            if self.search(domain, limit=1):
                raise ValidationError(_(
                    'A Cash Plan for this Fiscal Year and Organization already exists.'
                ))
    
    
    # ─────────────────────────────────────────────
    # ORM Overrides
    # ─────────────────────────────────────────────
    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('parent_revision_id'):
    #             continue
    #         company_id = vals.get('company_id') or self.env.company.id
    #         fiscal_year_id = vals.get('fiscal_year_id')
    #         segment1 = vals.get('segment1')
    #         tier = vals.get('tier')
    #         if not all([company_id, fiscal_year_id, segment1, tier]):
    #             continue
    #         existing = self.search([
    #             ('company_id', '=', company_id),
    #             ('fiscal_year_id', '=', fiscal_year_id),
    #             ('segment1', '=', segment1),
    #             ('tier', '=', tier),
    #             ('parent_revision_id', '=', False),
    #         ], limit=1)
    #         if existing:
    #             raise ValidationError(_(
    #                 "A Cash Plan for this Fiscal Year and Organization already exists."
    #             ))
    #         if vals.get('name', '/') == '/':
    #             vals['name'] = (
    #                 self.env['ir.sequence'].next_by_code('annual.cash.plan')
    #                 or 'New'
    #             )
    #     return super().create(vals_list)


    def _get_sequence_code(self, plan_type, tier, is_debt_plan):
        """Return the ir.sequence code for this plan combination."""
        if is_debt_plan:
            return f'annual.cash.plan.debt.{plan_type}'
        tier_suffix = 't1' if tier == 'tier1' else 't2'
        return f'annual.cash.plan.{plan_type}.{tier_suffix}'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('parent_revision_id'):
                # Revisions keep the name assigned in _get_revision_copy_fields
                continue

            company_id     = vals.get('company_id') or self.env.company.id
            fiscal_year_id = vals.get('fiscal_year_id')
            segment1       = vals.get('segment1')
            tier           = vals.get('tier')
            plan_type      = vals.get('plan_type')
            is_debt        = vals.get('is_debt_plan', False)

            if is_debt:
                if not all([company_id, fiscal_year_id, segment1]):
                    continue
            else:
                if not all([company_id, fiscal_year_id, segment1, tier]):
                    continue

            domain = [
                ('company_id',         '=', company_id),
                ('fiscal_year_id',     '=', fiscal_year_id),
                ('segment1',           '=', segment1),
                ('plan_type',          '=', plan_type),
                ('is_debt_plan',       '=', is_debt),
                ('parent_revision_id', '=', False),
            ]
            if not is_debt:
                domain.append(('tier', '=', tier))

            if self.search(domain, limit=1):
                raise ValidationError(_(
                    "A Cash Plan for this Fiscal Year and Organization already exists."
                ))

            if vals.get('name', '/') == '/':
                seq_code = self._get_sequence_code(plan_type, tier, is_debt)
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(seq_code) or 'New'
                )

        return super().create(vals_list)

    
    def _is_revision_check_bypassed(self):
        if self.env.context.get('bypass_revision_checks'):
            return True
        param = self.env['ir.config_parameter'].sudo().get_param(
            'annual_cash_plan.bypass_revision_quarter_check', 'False'
        )
        return param.strip().lower() in ('1', 'true', 'yes')

    # ─────────────────────────────────────────────
    # Line change tracking (posted to chatter)
    # ─────────────────────────────────────────────
    def _line_track_label(self, line):
        """Readable name of a line for the chatter message."""
        acc = line.account_id.sudo().with_context(show_parent_account=True)
        return acc.display_name or _('(no account)')

    def _month_track_label(self, fname):
        """Convert 'month_01' into 'Jan 2027' based on the fiscal year."""
        idx = int(fname.split('_')[1])
        fy = self.fiscal_year_id
        if fy and fy.date_from:
            m = ((fy.date_from.month - 1 + idx - 1) % 12) + 1
            y = fy.date_from.year + (fy.date_from.month - 1 + idx - 1) // 12
            return f"{calendar.month_abbr[m]} {y}"
        return _("Month %s") % idx

    def _snapshot_line_values(self):
        """Store current month values of every line BEFORE saving."""
        snap = {}
        for rec in self:
            snap[rec.id] = {
                line.id: {
                    'label': rec._line_track_label(line),
                    **{f: line[f] for f in self._TRACKED_LINE_FIELDS},
                }
                for line in rec.line_ids
            }
        return snap

    def _after_line_changes_logged(self, rows):
        """Hook called after line changes are posted to the chatter.
        rows: list of (account, month, old_value, new_value).
        Overridden in tbip_cash_plan_tier_validation to notify approvers."""
        return

    def _post_line_changes(self, before):
        """Compare saved values with the snapshot and post a chatter note."""
        for rec in self:
            old_lines = before.get(rec.id, {})
            currency = rec.currency_id or rec.company_id.currency_id
            fmt = lambda v: formatLang(self.env, v or 0.0, currency_obj=currency)
            rows = []

            for line in rec.line_ids:
                old = old_lines.get(line.id)
                if old is None:
                    rows.append((rec._line_track_label(line), _('Line added'), '', ''))
                    continue
                changed = False
                for f in self._TRACKED_LINE_FIELDS:
                    if float_compare(old[f] or 0.0, line[f] or 0.0,
                                     precision_rounding=currency.rounding) != 0:
                        rows.append((old['label'], rec._month_track_label(f),
                                     fmt(old[f]), fmt(line[f])))
                        changed = True
                if changed and 'is_manually_edited' in line._fields:
                    line.write({'is_manually_edited': True})

            for lid in set(old_lines) - set(rec.line_ids.ids):
                rows.append((old_lines[lid]['label'], _('Line removed'), '', ''))

            if not rows:
                continue

            row_tpl = Markup(
                '<tr><td>%s</td><td>%s</td>'
                '<td style="text-align:right">%s</td>'
                '<td style="text-align:right">%s</td></tr>'
            )
            body = Markup(
                '<p><b>%s</b></p>'
                '<table class="table table-sm table-bordered">'
                '<thead><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead>'
                '<tbody>%s</tbody></table>'
            ) % (
                _('Cash plan lines modified'),
                _('Account'), _('Month'), _('Old Value'), _('New Value'),
                Markup('').join(row_tpl % r for r in rows),
            )
            rec.message_post(body=body, subtype_xmlid='mail.mt_note')
            rec._after_line_changes_logged(rows)

    def write(self, vals):
        if vals.get('active') is False:
            for rec in self:
                if rec.state == 'approved':
                    rec._check_revision_eligibility()

        # ── snapshot line values before saving ──
        track_lines = 'line_ids' in vals and not self.env.context.get('skip_line_tracking')
        before = self._snapshot_line_values() if track_lines else {}

        res = super().write(vals)

        # ── compare and post changes to chatter ──
        if track_lines:
            self._post_line_changes(before)

        for rec in self:
            if rec.state == 'pending_approval':
                for line in rec.line_ids:
                    if not line.approved_budget:
                        continue
                    total = sum(getattr(line, f'month_{i:02d}') for i in range(1, 13))
                    currency = line.currency_id or line.company_id.currency_id or self.env.company.currency_id
                    # if float_compare(total, line.approved_budget, precision_rounding=currency.rounding) < 0:
                    #     raise ValidationError(_(
                    #         "The total distributed amount (%(total)s) for Organization '%(org)s', Account '%(account)s' "
                    #         "must be equal to the Approved Budget (%(budget)s). "
                    #         "Please ensure the budget is fully distributed before submitting for approval."
                    #     ) % {
                    #         'org': line.segment1.display_name or _('(no organization)'),
                    #         'account': line.account_id.display_name or _('(no account)'),
                    #         'total':   '%.2f' % total,
                    #         'budget':  '%.2f' % line.approved_budget,
                    #     })
        return res

    def _check_revision_eligibility(self):
        """Guards run whenever an approved Annual Cash Plan is archived —
        i.e. whenever a revision is created via the revision engine (or a
        plain manual archive). Mirrors the checks previously enforced in
        the retired action_new_revision().

        Both checks are skipped when the source Budget Distribution has
        gone stale: a stale distribution is what forces the revision in
        the first place, so the normal timing/MCP-cleanup rules — designed
        to prevent arbitrary mid-quarter reshuffling — shouldn't block the
        very revision that's meant to fix the stale data.
        """
        self.ensure_one()
        if self._is_revision_check_bypassed():
            return

        source_dist = self.source_distribution_id
        distribution_is_stale = False
        if source_dist:
            active_field = 'active' if 'active' in source_dist._fields else 'x_active'
            distribution_is_stale = not source_dist[active_field]

        if distribution_is_stale:
            return

        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            return

        # ── Quarter-start timing check ────────────────────────────────
        fy_start_month = fy.date_from.month
        quarter_start_months = {
            ((fy_start_month - 1 + i * 3) % 12) + 1 for i in range(4)
        }
        today = fields.Date.context_today(self)
        if today.month not in quarter_start_months:
            sorted_starts = sorted(quarter_start_months)
            current_quarter_start = next(
                (m for m in sorted(quarter_start_months, reverse=True) if m <= today.month),
                max(quarter_start_months),
            )
            next_quarter_start = next(
                (m for m in sorted_starts if m > today.month),
                min(sorted_starts),
            )
            raise UserError(_(
                "Revisions can only be created at the start of a quarter.\n\n"
                "The current quarter started in %(curr)s. "
                "The next revision window opens in %(next)s.\n\n"
                "Quarter start months for this fiscal year: %(months)s."
            ) % {
                'curr':   calendar.month_name[current_quarter_start],
                'next':   calendar.month_name[next_quarter_start],
                'months': ', '.join(calendar.month_name[m] for m in sorted_starts),
            })

        # ── Existing current-quarter MCP check ─────────────────────────
        quarter_months = self._get_current_quarter_months_selection()
        month_values = [m['value'] for m in quarter_months]

        existing_mcp = self.env['monthly.cash.plan'].search([
            ('fiscal_year_id', '=', fy.id),
            ('month_selection', 'in', month_values),
            ('segment1', '=', self.segment1.id),
            ('plan_type', '=', self.plan_type),
            ('tier', '=', self.tier),
            ('company_id', '=', self.company_id.id),
            ('state', '!=', 'cancelled'),
        ])
        if existing_mcp:
            plan_details = '\n'.join([
                "%s (%s - %s)" % (
                    rec.name, rec.month_selection,
                    dict(rec._fields['state'].selection).get(rec.state, rec.state)
                )
                for rec in existing_mcp
            ])
            raise UserError(_(
                "Monthly Cash Plans already exist for the current quarter.\n\n"
                "Please cancel the following Monthly Cash Plans before "
                "creating a revision:\n\n%(plans)s"
            ) % {'plans': plan_details})
    

    def unlink(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only Cash Plans in Draft status can be deleted."))
        return super().unlink()
    
    def action_open_comparison(self):
        self.ensure_one()
        return {
            'name': 'Annual Cash Plan Preparation - Comparison View',
            'type': 'ir.actions.act_window',
            'res_model': 'acp.comparison.wizard',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_plan_id': self.id,
                'default_fiscal_year_id': self.fiscal_year_id.id,
                'default_segment1': self.segment1.id,
                'show_parent_account':True,
            }
        }
    
    
    # ─────────────────────────────────────────────
    # get_views: dynamic segment label / domain
    # Applies to both the header form/list AND the
    # embedded o2m line list inside the form.
    # ─────────────────────────────────────────────
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
            try:
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath('//field'):
                field_name = node.get('name')
                if not field_name or not field_name.startswith('segment'):
                    continue


                if field_name == 'segment1_domain':
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set('column_invisible', '1')
                    node.set('invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set('string', plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    pass

                else:
                    allowed_field  = f'allowed_{field_name}_ids'
                    allowed_values = getattr(
                        user, allowed_field, self.env['account.analytic.account']
                    )
                    allowed_ids = allowed_values.ids
                    if allowed_ids:
                        node.set(
                            'domain',
                            f"[('id','child_of',{allowed_ids}),"
                            f"('block_entries','=',False)]",
                        )
                    else:
                        node.set(
                            'domain',
                            f"[('plan_id','=',{plan.id}),"
                            f"('block_entries','=',False)]",
                        )

            is_debt = self.env.context.get('default_is_debt_plan', False)
            debt_fields = [
                'debt_type', 'payment_type', 'loan_reference',
                'creditor_name', 'loan_currency_id', 'exchange_rate', 'amount_in_kip',
            ]
            for debt_field in debt_fields:
                for node in arch.xpath(f'//field[@name="{debt_field}"]'):
                    node.set('column_invisible', '0' if is_debt else '1')
                    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        list_meta = res['views'].get('list')
        if list_meta and list_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(list_meta['arch'].encode('utf-8'))
                company = self.env.company
                for btn in tree_arch.xpath('//header/button'):
                    btn_name = btn.get('name')
                    if btn_name == 'action_payment_validate_tier' and company.mass_validate_label:
                        btn.set('string', company.mass_validate_label)
                    elif btn_name == 'action_payment_reject_tier' and company.mass_reject_label:
                        btn.set('string', company.mass_reject_label)
                list_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')
            except Exception:
                pass

        return res

    
    def _get_current_quarter_months_selection(self):
        self.ensure_one()
        fy = self.fiscal_year_id
        fy_start_month = fy.date_from.month
        today = fields.Date.context_today(self)
        # A fiscal year not started yet is in its first quarter, one that has
        # ended in its last; only a running year follows today's month.
        if today < fy.date_from:
            current_fy_index = 1
        elif fy.date_to and today > fy.date_to:
            current_fy_index = 12
        else:
            current_fy_index = ((today.month - fy_start_month) % 12) + 1
        current_quarter = (current_fy_index - 1) // 3
        first_fy_idx = current_quarter * 3 + 1
        months = []
        for offset in range(3):
            fy_idx = first_fy_idx + offset
            cal_month = ((fy_start_month - 1 + fy_idx - 1) % 12) + 1
            cal_year = (fy.date_from.year if cal_month >= fy_start_month else fy.date_from.year + 1)
            months.append({
                'value': str(cal_month),
                'display': f"{calendar.month_name[cal_month]} {cal_year}",
                'index': fy_idx,
            })
        return months
    
    def _get_next_version(self):
        """Increment version:
           1.0 -> 1.1
           1.9 -> 2.0
        """
        self.ensure_one()

        major, minor = self.version.split('.')
        major = int(major)
        minor = int(minor)

        if minor < 9:
            minor += 1
        else:
            major += 1
            minor = 0

        return f"{major}.{minor}"
    
    def _get_revision_copy_fields(self):
        self.ensure_one()

        next_version = self._get_next_version()

        base_name = self.base_name or self.name

        vals = {
            'state': 'draft',
            'version': next_version,
            'base_name': base_name,
            'name': f"{base_name}-{next_version}",
            'parent_revision_id': self.id,
        }

        vals['line_ids'] = [
            (0, 0, line.copy_data()[0])
            for line in self.line_ids
        ]

        return vals
    
    #def copy(self, default=None):
    #    self.ensure_one()

    #    default = dict(default or {})
    #    default.update(self._get_revision_copy_fields())

    #    return super(AnnualCashPlan, self).copy(default)

    def action_new_revision(self):
        self.ensure_one()

        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            raise UserError(_(
                "Please set a valid Fiscal Year before creating a revision."
            ))

        fy_start_month = fy.date_from.month
        quarter_start_months = set()
        for i in range(4):
            quarter_start_months.add(((fy_start_month - 1 + i * 3) % 12) + 1)

        today = fields.Date.context_today(self)
        current_month = today.month

        if current_month not in quarter_start_months:
            sorted_starts = sorted(quarter_start_months)

            current_quarter_start = None
            for m in sorted(quarter_start_months, reverse=True):
                if m <= current_month:
                    current_quarter_start = m
                    break
            if current_quarter_start is None:
                current_quarter_start = max(quarter_start_months)

            next_quarter_start = None
            for m in sorted_starts:
                if m > current_month:
                    next_quarter_start = m
                    break
            if next_quarter_start is None:
                next_quarter_start = min(sorted_starts)

            raise UserError(_(
                "Revisions can only be created at the start of a quarter.\n\n"
                "The current quarter started in %(curr)s. "
                "The next revision window opens in %(next)s.\n\n"
                "Quarter start months for this fiscal year: %(months)s."
            ) % {
                'curr':   calendar.month_name[current_quarter_start],
                'next':   calendar.month_name[next_quarter_start],
                'months': ', '.join(
                    calendar.month_name[m] for m in sorted_starts
                ),
            })

        # ── Only enforce the "cancel existing quarter MCPs" rule when the
        # source Budget Distribution is still valid. If it has been archived
        # (revised), the revision is *forced* precisely to route around the
        # now-stale MCP(s) in the current quarter — so skip this check and
        # let the revision proceed with those MCPs still in place.
        distribution_is_stale = (
            self.source_distribution_id and not self.source_distribution_id.active
        )

        if not distribution_is_stale:
            quarter_months = self._get_current_quarter_months_selection()
            month_values = [m['value'] for m in quarter_months]

            existing_mcp = self.env['monthly.cash.plan'].search([
                ('fiscal_year_id', '=', fy.id),
                ('month_selection', 'in', month_values),
                ('segment1', '=', self.segment1.id),
                ('plan_type', '=', self.plan_type),
                ('tier', '=', self.tier),
                ('company_id', '=', self.company_id.id),
                ('state', '!=', 'cancelled'),
            ])

            if existing_mcp:
                plan_details = '\n'.join([
                    "%s (%s - %s)" % (
                        rec.name,
                        rec.month_selection,
                        dict(rec._fields['state'].selection).get(
                            rec.state,
                            rec.state
                        )
                    )
                    for rec in existing_mcp
                ])

                raise UserError(_(
                    "Monthly Cash Plans already exist for the current quarter.\n\n"
                    "Please cancel the following Monthly Cash Plans before "
                    "creating a revision:\n\n%(plans)s"
                ) % {
                    'plans': plan_details,
                })

        new_record = self.copy()
        self.action_archive()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Annual Cash Plan Revision',
            'res_model': 'annual.cash.plan',
            'view_mode': 'form',
            'res_id': new_record.id,
            'target': 'current',
        }
        
    def action_view_previous_revision(self):
        self.ensure_one()

        if not self.parent_revision_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': 'Previous Revision',
            'res_model': 'annual.cash.plan',
            'view_mode': 'form',
            'res_id': self.parent_revision_id.id,
            'target': 'current',
        }
    
    # ─────────────────────────────────────────────
    # Fetch Methods
    # ─────────────────────────────────────────────

    # def fetch_from_budget(self):
    #     self.ensure_one()

    #     if not self.fiscal_year_id:
    #         raise ValidationError(_("Please set a Fiscal Year before fetching budget data."))

    #     if not self.segment1:
    #         raise ValidationError(_("Please set a Segment 1 (Organization) before fetching budget data."))

    #     # ── Determine the required chapter_type based on plan context ──────────
    #     if self.is_debt_plan:
    #         if self.plan_type == 'expenditure':
    #             required_chapter_type = 'debt_payment'
    #         else:  # revenue
    #             required_chapter_type = 'debt_receipt'
    #     else:
    #         chapter_type_map = {
    #             'revenue':     'income',
    #             'expenditure': 'expense',
    #         }
    #         required_chapter_type = chapter_type_map.get(self.plan_type)

    #     domain = [
    #         ('budget_id.fiscal_year_id', '=', self.fiscal_year_id.id),
    #         ('budget_id.company_id',     '=', self.company_id.id),
    #         ('budget_id.state',          'in', ['confirm', 'validate', 'done']),
    #         ('segment1',                 '=', self.segment1.id),
    #     ]

    #     if required_chapter_type:
    #         domain.append(
    #             ('account_sub_chapter_id.chapter_type', '=', required_chapter_type)
    #         )

    #     distributions = self.env['budget.distribution'].search(domain)

    #     if not distributions:
    #         # Build a human-readable label for the error message
    #         chapter_type_labels = {
    #             'income':       _('Income'),
    #             'expense':      _('Expense'),
    #             'debt_payment': _('Debt Payment'),
    #             'debt_receipt': _('Debt Receipt'),
    #         }
    #         raise ValidationError(_(
    #             "No approved budget distributions found for Fiscal Year '%(fy)s', "
    #             "Organisation '%(org)s', plan type '%(ptype)s', "
    #             "and sub-chapter type '%(ctype)s'."
    #         ) % {
    #             'fy':    self.fiscal_year_id.name,
    #             'org':   self.segment1.name,
    #             'ptype': dict(self._fields['plan_type'].selection).get(
    #                         self.plan_type, self.plan_type),
    #             'ctype': chapter_type_labels.get(
    #                         required_chapter_type, required_chapter_type),
    #         })

    #     # ── Aggregate distributions by line key ───────────────────────────────
    #     def _line_key(rec):
    #         return (
    #             rec.account_id.id,
    #             rec.segment2.id,  rec.segment3.id,  rec.segment4.id,
    #             rec.segment5.id,  rec.segment6.id,  rec.segment7.id,
    #             rec.segment8.id,  rec.segment9.id,  rec.segment10.id,
    #         )

    #     existing_map = {_line_key(l): l for l in self.line_ids}

    #     from collections import defaultdict
    #     agg  = defaultdict(float)
    #     meta = {}

    #     for dist in distributions:
    #         key = (
    #             dist.account_id.id,
    #             dist.segment2.id,  dist.segment3.id,  dist.segment4.id,
    #             dist.segment5.id,  dist.segment6.id,  dist.segment7.id,
    #             dist.segment8.id,  dist.segment9.id,  dist.segment10.id,
    #         )
    #         agg[key]  += dist.approved_amount
    #         meta[key]  = dist

    #     lines_to_create = []

    #     for key, total_approved in agg.items():
    #         dist          = meta[key]
    #         existing_line = existing_map.get(key)

    #         if existing_line:
    #             existing_line.approved_budget = total_approved
    #         else:
    #             lines_to_create.append({
    #                 'plan_id':         self.id,
    #                 'segment1':        self.segment1.id,
    #                 'account_id':      dist.account_id.id,
    #                 'segment2':        dist.segment2.id,
    #                 'segment3':        dist.segment3.id,
    #                 'segment4':        dist.segment4.id,
    #                 'segment5':        dist.segment5.id,
    #                 'segment6':        dist.segment6.id,
    #                 'segment7':        dist.segment7.id,
    #                 'segment8':        dist.segment8.id,
    #                 'segment9':        dist.segment9.id,
    #                 'segment10':       dist.segment10.id,
    #                 'approved_budget': total_approved,
    #             })

    #     if lines_to_create:
    #         self.env['annual.cash.plan.line'].create(lines_to_create)
    def _filter_plan_lines(self, lines):
        """Distribution lines that belong to this plan.

        Debt / expenditure Tier 1: lines of the plan's organisation only.
        Revenue Tier 1 and Tier 2: lines of the plan's organisation and its children.
        Debt organisations' lines are kept only on Public Debt plans.
        Salary & Allowance accounts are included on expenditure plans (they
        are also planned in the Salary & Allowance Cash Plan).
        """
        self.ensure_one()
        exact_only = self.is_debt_plan or (
            self.tier == 'tier1' and self.plan_type != 'revenue'
        )
        if exact_only:
            lines = lines.filtered(
                lambda l: l.segment1 and l.segment1.id == self.segment1.id
            )
        elif self.tier in ('tier1', 'tier2'):
            allowed_segments = self.env['account.analytic.account'].search([
                ('id', 'child_of', self.segment1.id),      # itself + all children
            ])
            lines = lines.filtered(
                lambda l: l.segment1 and l.segment1 in allowed_segments
            )
        if not self.is_debt_plan:
            # Debt organisations' lines belong to the Public Debt plans.
            lines = lines.filtered(lambda l: not l.segment1.is_debt)
        return lines
    
    def _budget_distribution_source(self, raise_if_missing=True, use_stored=False):
        """The approved Budget Distribution (T1) of this plan's spending unit
        and its revenue or expenditure lines that belong to the plan: what
        Fetch from Budget loads, and the only budget heads a line may use.

        Always returns at most ONE distribution: when several match, the one
        of the nearest organisation that has lines for this plan (latest first).

        raise_if_missing=False returns empty records instead of an error;
        use_stored=True takes the distribution the plan was fetched from
        when it has one.
        """
        self.ensure_one()
        self = self.with_context(show_parent_account=True)
        lines_field = 'revenue_line_ids' if self.plan_type == 'revenue' else 'expenditure_line_ids'
        empty_lines = self.env['budget.distribution.t1'].browse().mapped(lines_field)
        if not (self.fiscal_year_id and self.segment1):
            if raise_if_missing:
                raise ValidationError(_(
                    "Please set the Fiscal Year and the Organisation first."))
            return self.env['budget.distribution.t1'], empty_lines

        if use_stored and self.source_distribution_id:
            # The distribution the lines were fetched from (kept even when it
            # has since been revised, so existing lines stay valid).
            distributions_t1 = self.source_distribution_id
        else:
            # ── 1. Find approved budget.distribution.t1 records for this FY ──────
            distributions_t1 = self.env['budget.distribution.t1'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('company_id',     '=', self.company_id.id),
                ('state',          '=', 'approved'),
                ('x_active',       '=', True),
            ])

            if not distributions_t1:
                if not raise_if_missing:
                    return distributions_t1, empty_lines
                raise ValidationError(_(
                    "No approved Budget Distribution (T1) found for "
                    "Fiscal Year '%(fy)s'."
                ) % {'fy': self.fiscal_year_id.name})

            # ── 2. Filter distributions based on plan type ───────────────────────
            # Debt: budget is always distributed at the parent (Ministry) level.
            # Tier 1: distribution owned by the plan's organisation; for revenue,
            #         if it has none, the nearest parent's distribution.
            # Tier 2: distribution owned by a parent of the plan's organisation.
            if self.is_debt_plan:
                ancestor_segments = self.env['account.analytic.account'].search([
                    ('id', 'parent_of', self.segment1.id),
                ])
                distributions_t1 = distributions_t1.filtered(
                    lambda d: d.segment1 and d.segment1 in ancestor_segments
                            and d.segment1.id != self.segment1.id
                )
            elif self.tier == 'tier1':
                all_approved = distributions_t1
                # Exact match: distribution owned by the selected organisation
                distributions_t1 = all_approved.filtered(
                    lambda d: d.segment1 and d.segment1.id == self.segment1.id
                )
                # Revenue only: if none, use the nearest parent that has one
                if not distributions_t1 and self.plan_type == 'revenue':
                    parent = self.segment1.parent_id
                    while parent and not distributions_t1:
                        distributions_t1 = all_approved.filtered(
                            lambda d, p=parent: d.segment1 and d.segment1.id == p.id
                        )
                        parent = parent.parent_id
            elif self.tier == 'tier2':
                ancestor_segments = self.env['account.analytic.account'].search([
                    ('id', 'parent_of', self.segment1.id),
                ])
                distributions_t1 = distributions_t1.filtered(
                    lambda d: d.segment1 and d.segment1 in ancestor_segments
                            and d.segment1.id != self.segment1.id  # must be a true parent
                )

            # ── 2b. Keep ONE distribution: nearest organisation that has lines ──
            if len(distributions_t1) > 1:
                Analytic = self.env['account.analytic.account']
                ordered = distributions_t1.sorted(lambda d: (
                    -Analytic.search_count([('id', 'parent_of', d.segment1.id)]),  # nearest first
                    -d.id,                                                          # latest first
                ))
                distributions_t1 = next(
                    (d for d in ordered if self._filter_plan_lines(d.mapped(lines_field))),
                    ordered[:1],
                )

            if not distributions_t1 and not raise_if_missing:
                return distributions_t1, empty_lines
            if not distributions_t1:
                tier_label = (
                    _('Debt')
                    if self.is_debt_plan
                    else dict(self._fields['tier'].selection).get(self.tier, self.tier)
                )
                raise ValidationError(_(
                    "No approved Budget Distribution (T1) found for "
                    "Fiscal Year '%(fy)s' and Organisation '%(org)s' "
                    "(Tier: %(tier)s)."
                ) % {
                    'fy':   self.fiscal_year_id.name,
                    'org':  self.segment1.name,
                    'tier': tier_label,
                })

        # ── 3 + 4. Lines of the chosen distribution that belong to this plan ──
        source_lines = self._filter_plan_lines(distributions_t1.mapped(lines_field))

        if not source_lines and raise_if_missing:
            raise ValidationError(_(
                "No %(type)s distribution lines found for Fiscal Year '%(fy)s' "
                "and Organisation '%(org)s'."
            ) % {
                'type': _('revenue') if self.plan_type == 'revenue' else _('expenditure'),
                'fy':   self.fiscal_year_id.name,
                'org':  self.segment1.name,
            })

        return distributions_t1, source_lines

    def _budget_distribution_account_ids(self):
        """Accounts (budget heads) of the spending unit's Budget Distribution;
        empty when there is none."""
        self.ensure_one()
        _dist, lines = self._budget_distribution_source(raise_if_missing=False, use_stored=True)
        return set(lines.with_context(show_parent_account=True).account_id.ids)

    @api.depends('fiscal_year_id', 'segment1', 'plan_type', 'tier', 'is_debt_plan',
                 'company_id', 'source_distribution_id')
    def _compute_allowed_account_ids(self):
        for rec in self:
            rec.allowed_account_ids = [(6, 0, list(rec._budget_distribution_account_ids()))]

    def _raise_if_not_budget_head(self, account, allowed_ids):
        """Refuse an account that is not in the spending unit's Budget
        Distribution (allowed_ids, from _budget_distribution_account_ids)."""
        self.ensure_one()
        account = account.with_context(show_parent_account=True)
        if account.id in allowed_ids:
            return
        if not allowed_ids:
            raise ValidationError(_(
                "%(org)s has no approved Budget Distribution for fiscal year "
                "%(fy)s, so no account can be added.\n\n"
                "Approve the Budget Distribution, then use Fetch from Budget."
            ) % {'org': self.segment1.display_name or '',
                 'fy': self.fiscal_year_id.name or ''})
        raise ValidationError(_(
            "Account %(account)s is not part of the Budget Distribution of "
            "%(org)s.\n\n"
            "Only the accounts distributed to this spending unit can be used. "
            "Choose one of them, or use Fetch from Budget."
        ) % {'account': account.display_name, 'org': self.segment1.display_name or ''})

    def fetch_from_budget(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before fetching budget data."))

        if not self.segment1:
            raise ValidationError(_("Please set a Segment 1 (Organization) before fetching budget data."))

        # Budget distribution lines legitimately carry parent ("view") accounts,
        # so every read below must be able to see them.
        self = self.with_context(show_parent_account=True)

        distributions_t1, source_lines = self._budget_distribution_source()

        distributions_t1.ensure_one()
        self.source_distribution_id = distributions_t1.id

        # ── Revenue Tier 1: exclude Customs Department and its children ─────
        # (unless Customs Department itself is the selected organisation)
        if self.plan_type == 'revenue' and self.tier == 'tier1' and not self.is_debt_plan:
            Analytic = self.env['account.analytic.account']
            excluded_org_codes = ['1000000090200000']   # Customs Department
            excluded_roots = Analytic.search([
                ('code', 'in', excluded_org_codes),
                ('id', '!=', self.segment1.id),
            ])
            if excluded_roots:
                excluded_orgs = Analytic.search([('id', 'child_of', excluded_roots.ids)])
                source_lines = source_lines.filtered(
                    lambda l: not l.segment1 or l.segment1 not in excluded_orgs)

        # ── 5. Aggregate by (account_id, segment1..segment10) ────────────────
        def _line_key(rec):
            return (
                rec.budget_ceiling_type_id.id,
                rec.account_id.id,
                rec.segment1.id,
                rec.segment2.id,  rec.segment3.id,  rec.segment4.id,
                rec.segment5.id,  rec.segment6.id,  rec.segment7.id,
                rec.segment8.id,  rec.segment9.id,  rec.segment10.id,
            )

        # ── 6. Drop existing lines and create new ones ────────────────────────────
        self.line_ids.unlink()

        agg  = defaultdict(float)
        meta = {}

        for dist_line in source_lines:
            key      = _line_key(dist_line)
            agg[key] += dist_line.revised_distribution
            meta[key] = dist_line

        lines_to_create = []

        for key, total_approved in agg.items():
            dist_line = meta[key]

            lines_to_create.append({
                'plan_id':         self.id,
                'account_id':      dist_line.account_id.id,
                'segment1':        dist_line.segment1.id,
                'segment2':        dist_line.segment2.id,
                'segment3':        dist_line.segment3.id,
                'segment4':        dist_line.segment4.id,
                'segment5':        dist_line.segment5.id,
                'segment6':        dist_line.segment6.id,
                'segment7':        dist_line.segment7.id,
                'segment8':        dist_line.segment8.id,
                'segment9':        dist_line.segment9.id,
                'segment10':       dist_line.segment10.id,
                'approved_budget': total_approved,
                'budget_ceiling_type_id': dist_line.budget_ceiling_type_id.id,
                # Revenue and expenditure lines carry their account's method
                # (or the header Organisation's, when the COA sets none);
                # debt lines carry the plan's own, which Distribute Data applies.
                'planning_method': (
                    self.planning_method if self.is_debt_plan
                    else dist_line.account_id._get_effective_acp_planning(
                        self.plan_type, self.segment1)[0]
                ),
            })

        if lines_to_create:
            new_lines = self.env['annual.cash.plan.line'].sudo().with_context(
                show_parent_account=True).create(lines_to_create)
            # Lines are rebuilt: months already planned by Monthly Cash Plans
            # come back from those plans instead of starting at 0.
            locked, planned, months_with_plan = self._locked_month_amounts()
            if locked:
                for new_line in new_lines:
                    vals = self._locked_month_values(new_line, locked, planned, months_with_plan)
                    if any(vals.values()):
                        new_line.with_context(skip_budget_total_check=True).write(vals)
    
    def distribute_data(self):
        self.ensure_one()

        if self.planning_method == 'manual':
            raise UserError(_("Distribution is not applicable for Manual planning method."))

        if self.planning_method in ('commitment', 'auto_populate'):
            raise UserError(_(
                "This planning method uses 'Fetch from Commitment' to populate values directly, "
                "not 'Distribute Data'."
            ))
        
        if not self.line_ids:
            raise UserError(_("No lines found. Please fetch budget data first."))
        
        locked_count, planned, months_with_plan = self._locked_month_amounts()
        remaining_months = 12 - locked_count
        if remaining_months <= 0:
            raise UserError(_(
                "All months of this Fiscal Year already have Monthly Cash Plans. "
                "There is nothing left to distribute."
            ))

        currency = self.currency_id or self.company_id.currency_id
        precision = currency.decimal_places

        locked_data = (planned, months_with_plan)
        if self.planning_method == 'equal_distribution':
            lines_to_distribute = self.line_ids
            self._do_equal_distribution(lines_to_distribute, locked_count, remaining_months, precision,
                                        locked_data)
        elif self.planning_method == 'coa':
            lines_equal = self.line_ids.filtered(lambda l: l.planning_method in ('equal_distribution', False))
            lines_trend = self.line_ids.filtered(lambda l: l.planning_method == 'previous_year')
            if lines_equal:
                self._do_equal_distribution(lines_equal, locked_count, remaining_months, precision,
                                            locked_data)
            # Each account (or its parents / Sub Group / Group / the Organisation) sets its own Trend Years
            # and Growth Rate, so lines are averaged in groups that share both.
            trend_groups = defaultdict(lambda: self.env['annual.cash.plan.line'])
            for line in lines_trend:
                _method, years, growth = line.account_id._get_effective_acp_planning(
                    self.plan_type, self.segment1)
                trend_groups[(years, growth)] |= line
            for (years, growth), group in trend_groups.items():
                self._distribute_previous_year(locked_count=locked_count, lines=group,
                                            locked_data=locked_data, trend_years=years,
                                            growth_rate=growth)
        elif self.planning_method == 'previous_year':
            self._distribute_previous_year(locked_count=locked_count, lines=self.line_ids,
                                        locked_data=locked_data)

    def _do_equal_distribution(self, lines, locked_count, remaining_months, precision,
                               locked_data=None):
        """Locked months keep what their Monthly Cash Plans planned; the rest of
        the Approved Budget is spread equally over the open months, rounding
        on the last one. All twelve months are written together."""
        planned, months_with_plan = locked_data or ({}, set())
        over_budget = []
        for line in lines:
            if not line.approved_budget:
                continue
            vals = self._locked_month_values(line, locked_count, planned, months_with_plan)
            locked_total = sum(vals.values())
            remaining_budget = line.approved_budget - locked_total
            month_indices = list(range(locked_count + 1, 13))

            if float_compare(remaining_budget, 0.0, precision_digits=precision) <= 0:
                # Already planned up to (or beyond) the budget: nothing left.
                vals.update({f'month_{i:02d}': 0.0 for i in month_indices})
                if remaining_budget < 0:
                    over_budget.append(line)
            else:
                base_amount = round(remaining_budget / remaining_months, precision)
                vals.update({f'month_{i:02d}': base_amount for i in month_indices})
                rounding_diff = round(remaining_budget - base_amount * remaining_months, precision)
                if rounding_diff:
                    last_key = f'month_{month_indices[-1]:02d}'
                    vals[last_key] = round(vals[last_key] + rounding_diff, precision)

            line.with_context(skip_budget_total_check=line in over_budget).write(vals)

        if over_budget:
            self.message_post(body=_(
                "Monthly Cash Plans already plan more than the Approved Budget on: "
                "%s. Their open months are set to 0."
            ) % ', '.join(l.account_id.display_name or '' for l in over_budget))


    def fetch_from_schedules(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please select Fiscal Year."))

        if not self.segment1:
            raise ValidationError(_("Please select Organisation."))

        self = self.with_context(show_parent_account=True)

        fy = self.fiscal_year_id

        fy_start_month = fy.date_from.month
        fy_start_year = fy.date_from.year

        def calendar_to_fy_index(month, year):
            for idx in range(1, 13):
                cal_month = ((fy_start_month - 1 + idx - 1) % 12) + 1
                year_offset = (fy_start_month - 1 + idx - 1) // 12
                cal_year = fy_start_year + year_offset

                if cal_month == month and cal_year == year:
                    return idx

            return None

        ############################################################
        # Clear existing values
        ############################################################

        zero_vals = {
            f"month_{i:02d}": 0.0
            for i in range(1, 13)
        }

        self.line_ids.with_context(system_distribute=True).write(zero_vals)

        ############################################################
        # Month text -> month number
        ############################################################

        MONTH_MAP = {
            "JAN": 1,
            "FEB": 2,
            "MAR": 3,
            "APR": 4,
            "MAY": 5,
            "JUN": 6,
            "JUL": 7,
            "AUG": 8,
            "SEP": 9,
            "OCT": 10,
            "NOV": 11,
            "DEC": 12,
        }

        ############################################################
        # Fetch validated schedules
        ############################################################

        schedules = self.env["debt.commitment.disbursement.schedule"].search([
            ("state", "=", "validated"),
            ("account_id", "!=", False),
        ])

        ############################################################
        # Aggregate
        #
        # Key:
        # (Organisation, Account)
        ############################################################

        totals = defaultdict(lambda: defaultdict(float))

        for schedule in schedules:

            month_text = ((schedule.disbursement_month or "").strip().upper()[:3])

            month = MONTH_MAP.get(month_text)


            if not month:
                continue

            try:
                year = int(schedule.disbursement_year)
            except Exception:
                continue

            fy_index = calendar_to_fy_index(month, year)

            if not fy_index:
                continue

            key = (
                self.segment1.id,
                schedule.account_id.id,
            )

            totals[key][fy_index] += (schedule.disbursement_amount_lak)

        ############################################################
        # Populate Cash Plan Lines
        ############################################################

        for line in self.line_ids:

            key = (
                line.segment1.id if line.segment1 else False,
                line.account_id.id if line.account_id else False,
            )

            monthly_amounts = totals.get(key, {})

            vals = {}

            for month_index in range(1, 13):
                vals[f"month_{month_index:02d}"] = (monthly_amounts.get(month_index, 0.0))

            line.with_context(system_distribute=True).write(vals)
            
    def _get_segment_field_map(self):
        """Map generic segmentN (used on annual.cash.plan.line, budget.distribution.t1
        lines, etc.) to the actual field name on account.analytic.line, which does NOT
        use segment1..segment10 — it uses account_id for the base plan plus
        x_plan2_id..x_plan8_id for subsequent plans."""
        AnalyticPlan = self.env['account.analytic.plan']
        AnalyticLine = self.env['account.analytic.line']
        field_map = {}
        for i in range(1, 11):
            seg_name = f'segment{i}'
            plan = AnalyticPlan.search([('segments', '=', seg_name)], limit=1)
            if not plan:
                continue
            al_field = plan._column_name() if hasattr(plan, '_column_name') else None
            if al_field and al_field in AnalyticLine._fields:
                field_map[seg_name] = al_field
        return field_map

    def _get_posting_account_ids(self, account):
        """The accounts whose transactions count for a plan line's account.

        A 'view' account (tbip_account_parent) is only a heading: nothing posts
        to it, so its figures are those of every non-view account beneath it,
        at any depth. A posting account counts for itself. show_parent_account
        keeps intermediate view accounts in the search, or the walk would stop
        at the first view level below the top.
        """
        if not account:
            return set()
        accounts = self.env['account.account'].with_context(show_parent_account=True).search([
            ('id', 'child_of', account.id),
        ])
        return set(accounts.filtered(lambda a: a.account_type != 'view').ids)

    def fetch_from_commitments(self):
        """Fill the open months of the Commitment-Based lines (every line when
        the plan itself is commitment / auto-populate) from the commitments
        raised in the fiscal year: the positive analytic lines flagged
        is_encumbrance (other / salary commitments, and the debt schedules'
        Principal / Interest / Penalty commitments, dated by their expected
        repayment date), by month of their date. Releases (negative lines:
        bills, reductions, cancellations) are not deducted, as for the
        Monthly Cash Plan's Commitment Amount. is_commitment lines are
        obligations (bills, payments), not commitments, and are not read.

        Matched on the line's Account and its full segment combination
        (Organisation and the other segments, as mapped by
        _get_segment_field_map), so two lines with the same Organisation and
        Account but different segments each get only their own commitments.
        Months that already have a Monthly Cash Plan keep its amounts."""
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please select Fiscal Year."))
        if self.plan_type == 'revenue':
            raise UserError(_("Fetch From Commitment is only available for Expenditure plans."))
        if not self.line_ids:
            raise ValidationError(_("Please fetch budget first."))

        locked, planned, months_with_plan = self._locked_month_amounts()

        if self.planning_method == 'coa':
            target_lines = self.line_ids.filtered(lambda l: l.planning_method == 'commitment')
        else:
            target_lines = self.line_ids
        if not target_lines:
            return

        fy = self.fiscal_year_id
        fy_start_month = fy.date_from.month
        fy_start_year = fy.date_from.year

        def calendar_to_fy_index(month, year):
            for idx in range(1, 13):
                cal_month = ((fy_start_month - 1 + idx - 1) % 12) + 1
                cal_year = fy_start_year + (fy_start_month - 1 + idx - 1) // 12
                if cal_month == month and cal_year == year:
                    return idx
            return None

        # segmentN -> analytic line column (e.g. segment1 -> x_plan4_id).
        # Only segments that have an analytic plan are compared: a segment
        # with no plan cannot be read from the analytic line.
        segment_field_map = self._get_segment_field_map()
        segments = [f'segment{i}' for i in range(1, 11) if f'segment{i}' in segment_field_map]

        analytic_lines = self.env['account.analytic.line'].search([
            ('is_encumbrance', '=', True),
            ('amount', '>', 0),
            ('date', '>=', fy.date_from),
            ('date', '<=', fy.date_to),
            ('company_id', '=', self.company_id.id),
        ])

        # Key: (Account, segment values...) -> {fy month index: amount}
        totals = defaultdict(lambda: defaultdict(float))
        for analytic in analytic_lines:
            if not analytic.date:
                continue
            fy_index = calendar_to_fy_index(analytic.date.month, analytic.date.year)
            if not fy_index:
                continue
            key = (analytic.general_account_id.id or False,) + tuple(
                analytic[segment_field_map[seg]].id or False for seg in segments
            )
            totals[key][fy_index] += analytic.amount

        for line in target_lines:
            key = (line.account_id.id or False,) + tuple(
                line[seg].id or False for seg in segments
            )
            monthly_amounts = totals.get(key, {})
            vals = self._locked_month_values(line, locked, planned, months_with_plan)
            for month_index in range(locked + 1, 13):
                vals[f"month_{month_index:02d}"] = monthly_amounts.get(month_index, 0.0)
            line.write(vals)

    def _get_cash_amounts_by_move_for_fy(self, moves, target_fy):
        """
        Returns {move_id: {(cal_month, cal_year): paid_amount}}
        using partial reconcile records so partial payments are respected,
        restricted to payments landing inside target_fy.
        """
        result = defaultdict(lambda: defaultdict(float))

        if not moves:
            return result

        move_line_ids = moves.mapped('line_ids').ids

        partials = self.env['account.partial.reconcile'].search([
            '|',
            ('debit_move_id', 'in', move_line_ids),
            ('credit_move_id', 'in', move_line_ids),
        ])

        for partial in partials:
            if partial.debit_move_id.move_id in moves:
                invoice_move = partial.debit_move_id.move_id
            else:
                invoice_move = partial.credit_move_id.move_id

            pay_date = partial.max_date
            if not pay_date:
                continue

            if not (target_fy.date_from <= pay_date <= target_fy.date_to):
                continue

            result[invoice_move.id][(pay_date.month, pay_date.year)] += partial.amount

        return result


    def _distribute_previous_year(self, locked_count=0, lines=None, locked_data=None,
                                  trend_years=None, growth_rate=None):
        """
        Distribute monthly amounts based on the average of prior fiscal
        years' actuals (vendor bills for expenditure, receipts/customer
        invoices for revenue), adjusted by the growth rate
        (previous_year_percentage).

        Looks back up to `planning_trend_years` fiscal years. Two rules
        govern the averaging denominator:

        1. Nonexistent fiscal years are never counted. If trend_years=5
        but only 2 prior fiscal years exist, the average is only ever
        taken over those 2 - never diluted by years that were never
        set up.
        2. Within years that DO exist, a given FY-relative month only
        contributes to that month's average if it actually had a
        bill/payment. A prior year with zero activity in, say, July
        does not drag July's average down - it's excluded from July's
        denominator entirely, not treated as a real zero.

        average_amount = sum(actual for that FY-relative month, across
                            only the prior years that had activity that
                            month) / (count of prior years with activity
                            that month)
        final_amount   = average_amount + average_amount * growth_rate

        Accrual basis  → use invoice/bill amounts (invoice_date month)
        Cash basis     → use actual payment amounts (payment date month),
                        partial payments respected

        If only one prior fiscal year exists (or planning_trend_years == 1),
        this reduces to exactly the previous single-year behaviour.
        """
        self.ensure_one()

        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            raise UserError(_("Cannot distribute: Fiscal Year has no start date."))

        # ── 1. How many years to look back (the account's, on COA plans) ──────
        trend_years = trend_years or self.planning_trend_years or 1

        # ── 2. Resolve the prior fiscal years that actually exist ──────────────
        prev_fys = self.env['account.fiscal.year'].search([
            ('company_id', '=', self.company_id.id),
            ('date_to',    '<', fy.date_from),
        ], order='date_to desc', limit=trend_years)

        if not prev_fys:
            raise UserError(_(
                "No previous Fiscal Year found before '%s'. "
                "Cannot perform trend-based distribution."
            ) % fy.name)

        # ── 3. Accounting method / move type / growth rate ──────────────────────
        accounting_method = self.company_id.accounting_method
        move_type = 'in_invoice' if self.plan_type == 'expenditure' else 'out_invoice'
        # The account's Growth Rate on COA plans; the plan's own otherwise.
        if growth_rate is None:
            growth_rate = self.previous_year_percentage or 0.0

        # ── 4. Accumulate sums AND per-month contributing-year counts ──────────
        # key = (segment1..10 ids, account_id) -> {fy_idx (1-12): summed_amount}
        sum_actuals = defaultdict(lambda: defaultdict(float))
        # key = (segment1..10 ids, account_id) -> {fy_idx (1-12): count of years with activity}
        count_actuals = defaultdict(lambda: defaultdict(int))

        for py_fy in prev_fys:
            py_start_month = py_fy.date_from.month
            py_start_year = py_fy.date_from.year

            def py_index_to_cal(fy_idx, _sm=py_start_month, _sy=py_start_year):
                cal_month = ((_sm - 1 + fy_idx - 1) % 12) + 1
                year_offset = (_sm - 1 + fy_idx - 1) // 12
                return cal_month, _sy + year_offset

            move_domain = [
                ('move_type',    '=',  move_type),
                ('state',        '=',  'posted'),
                ('company_id',   '=',  self.company_id.id),
                ('invoice_date', '>=', py_fy.date_from),
                ('invoice_date', '<=', py_fy.date_to),
            ]
            py_moves = self.env['account.move'].search(move_domain)

            cash_payments_map = {}
            if accounting_method == 'cash_basis':
                cash_payments_map = self._get_cash_amounts_by_move_for_fy(py_moves, py_fy)

            # Tracks which (line_key, fy_idx) cells were touched THIS year only,
            # so each contributing year is counted exactly once per cell,
            # regardless of how many individual bills landed in that month.
            touched_this_year = set()

            for move in py_moves:
                move_seg_key = tuple(
                    getattr(move, f'segment{i}').id for i in range(1, 11)
                )

                for ml in move.invoice_line_ids:
                    if ml.display_type in ('line_section', 'line_note'):
                        continue
                    real_acc = ml.real_account_id or ml.account_id
                    if not real_acc:
                        continue
                    line_key = move_seg_key + (real_acc.id,)

                    if accounting_method == 'cash_basis':
                        pay_by_month = cash_payments_map.get(move.id, {})
                        if not pay_by_month:
                            continue

                        move_untaxed = sum(
                            l.price_subtotal
                            for l in move.invoice_line_ids
                            if l.display_type not in ('line_section', 'line_note')
                        )
                        line_ratio = (
                            ml.price_subtotal / move_untaxed
                            if move_untaxed else 0.0
                        )

                        for (pay_month, pay_year), paid_amt in pay_by_month.items():
                            for idx in range(1, 13):
                                pm, py = py_index_to_cal(idx)
                                if pm == pay_month and py == pay_year:
                                    contribution = paid_amt * line_ratio
                                    if contribution:
                                        sum_actuals[line_key][idx] += contribution
                                        touched_this_year.add((line_key, idx))
                                    break
                    else:
                        inv_date = move.invoice_date
                        if not inv_date:
                            continue
                        for idx in range(1, 13):
                            pm, py = py_index_to_cal(idx)
                            if pm == inv_date.month and py == inv_date.year:
                                if ml.price_subtotal:
                                    sum_actuals[line_key][idx] += ml.price_subtotal
                                    touched_this_year.add((line_key, idx))
                                break

            # This year contributed to every cell it touched - count it once each.
            for line_key, idx in touched_this_year:
                count_actuals[line_key][idx] += 1

        # ── 5. Apply averaged + growth-adjusted amounts to plan lines ──────────
        target_lines = lines if lines is not None else self.line_ids
        for plan_line in target_lines:
            plan_seg_key = tuple(
                getattr(plan_line, f'segment{i}').id for i in range(1, 11)
            )
            line_key = plan_seg_key + (plan_line.account_id.id,)

            monthly_sums = sum_actuals.get(line_key, {})
            monthly_counts = count_actuals.get(line_key, {})

            if locked_count:
                planned, months_with_plan = locked_data or ({}, set())
                month_vals = self._locked_month_values(plan_line, locked_count, planned, months_with_plan)
            else:
                month_vals = {}
            for fy_idx in range(locked_count + 1, 13):
                contributing_years = monthly_counts.get(fy_idx, 0)
                if contributing_years:
                    avg_amount = monthly_sums.get(fy_idx, 0.0) / contributing_years
                else:
                    avg_amount = 0.0
                growth_addition = avg_amount * growth_rate
                # No negative period: refunds or a negative growth rate stop at 0.
                month_vals[f'month_{fy_idx:02d}'] = max(avg_amount + growth_addition, 0.0)

            if month_vals:
                plan_line.with_context(skip_budget_total_check=True).write(month_vals)
    
    
    def _generated_mcp_domain(self, cal_month_val):
        """Monthly Cash Plans of this plan's organisation, type, tier (normal
        plans) and debt flag for one calendar month, not cancelled."""
        self.ensure_one()
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('month_selection', '=', cal_month_val),
            ('segment1', '=', self.segment1.id),
            ('plan_type', '=', self.plan_type),
            ('is_debt_plan', '=', self.is_debt_plan),
            ('company_id', '=', self.company_id.id),
            ('state', '!=', 'cancelled'),
        ]
        # Tier only applies to normal plans
        if not self.is_debt_plan:
            domain.append(('tier', '=', self.tier))
        return domain

    def _next_unplanned_quarter_first_index(self):
        """Fiscal-year index (1, 4, 7 or 10) of the first quarter whose first
        month has no Monthly Cash Plan yet, else False."""
        self.ensure_one()
        fy_start = self.fiscal_year_id.date_from.month
        MCP = self.env['monthly.cash.plan']
        for idx in (1, 4, 7, 10):
            cal_month = str(((fy_start - 1 + idx - 1) % 12) + 1)
            if not MCP.search_count(self._generated_mcp_domain(cal_month), limit=1):
                return idx
        return False

    def generate_monthly_cash_plan(self):
        self.ensure_one()

        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            raise UserError(_(
                "Cannot generate a Monthly Cash Plan: "
                "Fiscal Year has no start date."
            ))

        # First month of the next quarter that has no Monthly Cash Plan yet
        # (e.g. April once January exists), whatever today's date is. When
        # every quarter has one, today's quarter (its existing plan is used).
        first_fy_idx = self._next_unplanned_quarter_first_index()
        if not first_fy_idx:
            first_fy_idx = self._get_current_quarter_months_selection()[0]['index']
        cal_month_val = str(((fy.date_from.month - 1 + first_fy_idx - 1) % 12) + 1)

        existing = self.env['monthly.cash.plan'].search(
            self._generated_mcp_domain(cal_month_val),
            limit=1
        )

        if existing:
            # Generated on the Consolidated Cash Plan approval: a plan made
            # by hand for the month and still in Draft or under review is
            # approved with it, as a generated one would be; otherwise it
            # would keep asking for a review its source no longer needs.
            if (self.env.context.get('approve_generated_mcp')
                    and existing.state in ('draft', 'pending_approval')):
                existing._approve_system_generated(_(
                    "Approved by the system: generated from the approved "
                    "Annual Cash Plan %s."
                ) % self.display_name)
            return existing
            #raise UserError(_(
            #    "A Monthly Cash Plan for '%(month)s' already exists "
            #    "(%(ref)s, status: %(state)s).\n\n"
            #    "Please cancel it manually before approving this plan."
            #) % {
            #    'month': month_display,
            #    'ref': existing.name,
            #    'state': dict(
            #        existing._fields['state'].selection
            #    ).get(existing.state, existing.state),
            #})

        monthly_plan = self.env['monthly.cash.plan'].with_context(
            bypass_quarter_check=True,
        )._generate_from_annual_plan(
            annual_plan=self,
            month_index=first_fy_idx,
        )

        return monthly_plan

class AnnualCashPlanSummary(models.Model):
    _name = 'annual.cash.plan.summary'
    _description = 'Annual Cash Plan Variance Summary'

    plan_id = fields.Many2one('annual.cash.plan', string='Cash Plan', ondelete='cascade')
    currency_id = fields.Many2one(related='plan_id.currency_id')
    
    summary_type = fields.Selection([
        ('revenue', 'Estimated Revenue'),
        ('expenditure', 'Planned Expenditure'),
        ('variance', 'Variance (Net Cash)'),
    ], string='Cash Flow', required=True)
    
    segment1 = fields.Many2one('account.analytic.account', string='Organization')
    segment2 = fields.Many2one('account.analytic.account', string='Program')
    segment3 = fields.Many2one('account.analytic.account', string='Sub Program')
    segment4 = fields.Many2one('account.analytic.account', string='Project')
    segment5 = fields.Many2one('account.analytic.account', string='Activity')
    segment6 = fields.Many2one('account.analytic.account', string='Fund')
    segment7 = fields.Many2one('account.analytic.account', string='Location')
    segment8 = fields.Many2one('account.analytic.account', string='Sector')
    segment9 = fields.Many2one('account.analytic.account', string='Economic')
    segment10 = fields.Many2one('account.analytic.account', string='Function')
    account_chapter_id = fields.Many2one('account.chapter', string="Sub Group")
    account_id = fields.Many2one('account.account', string="Account")
    approved_budget = fields.Monetary(string="Approved Budget")
    
    month_01 = fields.Monetary(string='Month 1')
    month_02 = fields.Monetary(string='Month 2')
    month_03 = fields.Monetary(string='Month 3')
    month_04 = fields.Monetary(string='Month 4')
    month_05 = fields.Monetary(string='Month 5')
    month_06 = fields.Monetary(string='Month 6')
    month_07 = fields.Monetary(string='Month 7')
    month_08 = fields.Monetary(string='Month 8')
    month_09 = fields.Monetary(string='Month 9')
    month_10 = fields.Monetary(string='Month 10')
    month_11 = fields.Monetary(string='Month 11')
    month_12 = fields.Monetary(string='Month 12')
    
    total = fields.Monetary(string='Total', compute='_compute_total')
    
    month_label_01 = fields.Char(compute='_compute_month_labels')
    month_label_02 = fields.Char(compute='_compute_month_labels')
    month_label_03 = fields.Char(compute='_compute_month_labels')
    month_label_04 = fields.Char(compute='_compute_month_labels')
    month_label_05 = fields.Char(compute='_compute_month_labels')
    month_label_06 = fields.Char(compute='_compute_month_labels')
    month_label_07 = fields.Char(compute='_compute_month_labels')
    month_label_08 = fields.Char(compute='_compute_month_labels')
    month_label_09 = fields.Char(compute='_compute_month_labels')
    month_label_10 = fields.Char(compute='_compute_month_labels')
    month_label_11 = fields.Char(compute='_compute_month_labels')
    month_label_12 = fields.Char(compute='_compute_month_labels')

    def _compute_month_labels(self):
        import calendar
        for rec in self:
            fy = rec.plan_id.fiscal_year_id if rec.plan_id else False
            for idx in range(1, 13):
                label = f"Month {idx}"
                if fy and fy.date_from:
                    start = fy.date_from
                    month_num = ((start.month - 1 + idx - 1) % 12) + 1
                    label = f"{calendar.month_abbr[month_num]}"
                setattr(rec, f'month_label_{idx:02d}', label)

    @api.depends('month_01', 'month_02', 'month_03', 'month_04', 'month_05', 'month_06', 
                 'month_07', 'month_08', 'month_09', 'month_10', 'month_11', 'month_12')
    def _compute_total(self):
        for rec in self:
            rec.total = sum([getattr(rec, f'month_{i:02d}') for i in range(1, 13)])
