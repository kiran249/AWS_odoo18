from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectYearLine(models.Model):
    _name = 'project.year.line'
    _description = 'Project Year-Wise Cost Breakdown'
    _order = 'fiscal_year_id'

    project_id = fields.Many2one('project.project', string='Project', required=True, ondelete='cascade')
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year', required=True)
    amount = fields.Monetary(string='Amount (LAK)', currency_field='currency_id', required=True)
    currency_id = fields.Many2one(related='project_id.currency_id')
    notes = fields.Char(string='Notes', translate=True)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.mapped('project_id')._flag_procurement_lines_updated()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {'amount', 'fiscal_year_id'} & set(vals.keys()):
            self.mapped('project_id')._flag_procurement_lines_updated()
        return res

    def unlink(self):
        projects = self.mapped('project_id')
        res = super().unlink()
        projects._flag_procurement_lines_updated()
        return res


class ProjectMilestoneExtend(models.Model):
    _inherit = 'project.milestone'

    deliverable = fields.Char(string='Deliverable / Output', translate=True)
    # Set on milestones copied from a contract's payment milestones, so they
    # can be matched (no duplicates) and dropped when the contract is unlinked.
    source_contract_id = fields.Many2one(
        'purchase.order', string='From Contract', readonly=True, copy=False)
    source_milestone_ref = fields.Integer(
        string='Contract Milestone Ref', readonly=True, copy=False,
        help="ID of the contract payment milestone this row was copied from.")
    payment_amount = fields.Monetary(string='Payment Amount', currency_field='currency_id')
    currency_id = fields.Many2one(related='project_id.currency_id')
    payment_status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('delayed', 'Delayed'),
    ], string='Payment Status', default='pending')


class ProjectFundingRatio(models.Model):
    _name = 'project.funding.ratio'
    _description = 'Project Funding Ratio'

    project_id = fields.Many2one('project.project', string='Project', required=True, ondelete='cascade')
    funding_agency_id = fields.Many2one(
        'account.analytic.account', string='Funding Source',
        required=True)
    percentage = fields.Float(string='Percentage (%)', required=True)
    amount = fields.Monetary(string='Amount (LAK)', currency_field='currency_id')
    currency_id = fields.Many2one(related='project_id.currency_id')
    # The picker domain is computed on the project. A domain attribute must
    # be a list literal or a plain field name - "parent.funding_source_domain"
    # parses as an attribute access and is rejected - so the parent's value is
    # mirrored here and referenced by name from the line.
    funding_source_domain = fields.Json(
        related='project_id.funding_source_domain',
        string='Funding Source Domain')

    # Original currency of the funding agreement (e.g. a donor grant in USD).
    # LAK (amount) stays the base used everywhere else; the original-currency
    # amount is kept alongside it, converted at the line's rate.
    original_currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id,
        help="Currency of the funding agreement. Leave LAK for local funds.")
    # Stored and editable: always LAK / rate (equal to the LAK amount on a LAK
    # line), so existing lines are filled in on upgrade; typing it on a
    # foreign-currency line drives the LAK amount (see onchange below).
    amount_original = fields.Monetary(
        string='Amount (Currency)', currency_field='original_currency_id',
        compute='_compute_amount_original', store=True, readonly=False,
        help="Amount in the funding agreement's currency.")
    exchange_rate = fields.Float(
        string='Rate', digits=(16, 6), default=1.0,
        help="LAK for 1 unit of the currency, taken from the system currency "
             "rates (Accounting > Configuration > Currencies) when the "
             "currency is picked.")

    def _is_foreign(self):
        company_currency = self.env.company.currency_id
        return bool(self.original_currency_id) and self.original_currency_id != company_currency

    # Not on exchange_rate: changing the rate keeps the agreement amount and
    # moves the LAK amount (onchange below).
    @api.depends('amount', 'original_currency_id')
    def _compute_amount_original(self):
        for line in self:
            rate = line.exchange_rate if line._is_foreign() else 1.0
            line.amount_original = (line.amount or 0.0) / (rate or 1.0)

    # Live (onchange) calculation against the project's Total Cost Estimate:
    # enter a % -> amount fills; enter an amount -> % back-fills. Reacts in the
    # form immediately, without saving the record.
    @api.onchange('percentage')
    def _onchange_percentage(self):
        total = self.project_id.cost_estimate_total or 0.0
        self.amount = total * (self.percentage or 0.0) / 100.0

    @api.onchange('amount')
    def _onchange_amount(self):
        total = self.project_id.cost_estimate_total or 0.0
        self.percentage = (self.amount / total * 100.0) if total else 0.0

    @api.onchange('original_currency_id')
    def _onchange_original_currency(self):
        company = self.env.company
        if self._is_foreign():
            # Rate as LAK per 1 unit of the currency, at today's rate.
            self.exchange_rate = self.original_currency_id._convert(
                1.0, company.currency_id, company, fields.Date.context_today(self),
                round=False)
        else:
            self.exchange_rate = 1.0

    @api.onchange('amount_original', 'exchange_rate')
    def _onchange_amount_original(self):
        # Foreign currency: the agreement amount drives the LAK amount (and
        # so the %). LAK lines are driven by % / amount as before.
        if self._is_foreign():
            self.amount = (self.amount_original or 0.0) * (self.exchange_rate or 1.0)
            total = self.project_id.cost_estimate_total or 0.0
            self.percentage = (self.amount / total * 100.0) if total else 0.0


class ProjectBudgetCombination(models.Model):
    """Read-only budget view on the project: one row per source of fund
    (single source -> one row, multiple -> N rows). Organization, Program,
    Geo-Location and Budget Code are the project's own (repeated on every row);
    only the Source of Fund varies. Each row is a complete segment combination
    whose approved budget is fetched independently (exact match, no summation).

    Rows are rebuilt from the project's funding configuration by the project's
    Get Budget action; the user never edits this table directly."""
    _name = 'project.budget.combination'
    _description = 'Project Budget Combination'

    project_id = fields.Many2one(
        'project.project', string='Project Ref', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='project_id.currency_id')
    # Full combination (all read-only; sourced from the project header).
    account_id = fields.Many2one(
        'account.analytic.account', string='Project', readonly=True,
        help="The project's analytic account (Segment 6), written back to the plan.")
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization', readonly=True)
    program_id = fields.Many2one(
        'account.analytic.account', string='Program', readonly=True)
    geo_segment_id = fields.Many2one(
        'account.analytic.account', string='Geo-Location', readonly=True)
    funding_agency_id = fields.Many2one(
        'account.analytic.account', string='Source of Fund', readonly=True)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string='Fiscal Year', readonly=True,
        help="For multi-year projects there is one combination per fiscal year "
             "(from the year-wise cost breakdown); the Annual Procurement Plan "
             "pulls only the combinations for its own fiscal year.")
    budget_code_id = fields.Many2one(
        'account.account', string='Budget Code', readonly=True)
    percentage = fields.Float(string='Percentage (%)', readonly=True)
    amount = fields.Monetary(
        string='Amount (LAK)', currency_field='currency_id', readonly=True)
    approved_amount = fields.Monetary(
        string='Available Budget', currency_field='currency_id', readonly=True)

    @api.depends('funding_agency_id', 'amount')
    def _compute_display_name(self):
        for rec in self:
            src = rec.funding_agency_id.display_name or 'No Source of Fund'
            rec.display_name = '%s — %s' % (src, '{:,.0f}'.format(rec.amount or 0.0))


class ProjectGeoAllocation(models.Model):
    """Beneficiary Location Breakdown: how the Total Cost Estimate is shared
    across the locations that receive the project's benefits.

    Records only. The Geo-Location analytic segment (x_plan5_id -> segment4)
    still comes from the project's single Physical Project Location header, so
    nothing here reaches Budget Combinations or the Annual Procurement Plan.

    A row may stop at any level: pick a Province and leave the rest empty, or
    drill all the way down to a Village. The deepest level selected is the
    location the allocation applies to (`location_id`)."""
    _name = 'project.geo.allocation'
    _description = 'Project Beneficiary Location Allocation'
    _order = 'project_id, sequence, id'

    sequence = fields.Integer(default=10)
    project_id = fields.Many2one(
        'project.project', string='Project', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='project_id.currency_id')

    province_id = fields.Many2one(
        'account.analytic.account', string='Province', required=True)
    district_id = fields.Many2one(
        'account.analytic.account', string='District')
    sub_district_id = fields.Many2one(
        'account.analytic.account', string='Sub-district')
    village_id = fields.Many2one(
        'account.analytic.account', string='Village')

    location_id = fields.Many2one(
        'account.analytic.account', string='Location',
        compute='_compute_location_id', store=True, readonly=True,
        help="Deepest level selected on this row — the location this share of "
             "the project cost is allocated to.")

    percentage = fields.Float(string='Percentage (%)', required=True)
    amount = fields.Monetary(string='Amount', currency_field='currency_id')
    # Who benefits in this location. With several locations each row carries
    # its own beneficiaries; a single location keeps them on the project.
    beneficiary_ids = fields.Many2many(
        'project.beneficiary',
        'project_geo_allocation_beneficiary_rel', 'allocation_id', 'beneficiary_id',
        string='Beneficiaries')
    # The last state the form saw for is_budget_location, so the project's
    # onchange can tell which toggle was just pressed. _origin cannot do
    # this: it reports the saved database value, so after one toggle in an
    # unsaved form the row that was flagged on load looks "already flagged"
    # for ever and clears itself when picked again.
    budget_location_seen = fields.Boolean(
        compute='_compute_budget_location_seen',
        store=False, readonly=False)

    @api.depends('project_id')
    def _compute_budget_location_seen(self):
        for rec in self:
            rec.budget_location_seen = rec._origin.is_budget_location

    is_budget_location = fields.Boolean(
        string='Budget',
        help="The row whose location is the project's Geo-Location analytic "
             "segment, which the budget is matched against. Benefits are "
             "shared across every row; the budget is drawn from one. Exactly "
             "one row carries this, defaulted to the largest share.")

    # ── Computed ──────────────────────────────────────────────────────────────

    @api.depends('province_id', 'district_id', 'sub_district_id', 'village_id')
    def _compute_location_id(self):
        for line in self:
            line.location_id = (
                line.village_id
                or line.sub_district_id
                or line.district_id
                or line.province_id
            )

    def _location_chain(self):
        """The row's selected levels, outermost first, stopping at the first gap.

        Used to detect rows that cover the same geography: a chain that is a
        prefix of another row's chain means one location contains the other."""
        self.ensure_one()
        chain = []
        for level in (self.province_id, self.district_id,
                      self.sub_district_id, self.village_id):
            if not level:
                break
            chain.append(level.id)
        return tuple(chain)

    def _location_label(self, account=None):
        """Full stored path for messages. The breakdown list abbreviates cells
        to their own level, which would make an error message ambiguous."""
        self.ensure_one()
        account = self.location_id if account is None else account
        return account.with_context(geo_leaf_name=False).display_name

    # ── Live percentage / amount calculation ──────────────────────────────────
    # Same behaviour as the Funding Sources table: enter a % -> amount fills;
    # enter an amount -> % back-fills, against the project's Total Cost Estimate.

    @api.onchange('percentage')
    def _onchange_percentage(self):
        total = self.project_id.cost_estimate_total or 0.0
        self.amount = total * (self.percentage or 0.0) / 100.0

    @api.onchange('amount')
    def _onchange_amount(self):
        total = self.project_id.cost_estimate_total or 0.0
        self.percentage = (self.amount / total * 100.0) if total else 0.0

    # ── Cascading pickers: choosing a level clears everything below it ────────

    @api.onchange('province_id')
    def _onchange_province_id(self):
        self.district_id = False
        self.sub_district_id = False
        self.village_id = False

    @api.onchange('district_id')
    def _onchange_district_id(self):
        self.sub_district_id = False
        self.village_id = False

    @api.onchange('sub_district_id')
    def _onchange_sub_district_id(self):
        self.village_id = False

    # ── Constraints ───────────────────────────────────────────────────────────

    @api.constrains('percentage')
    def _check_percentage_range(self):
        for line in self:
            if line.percentage <= 0 or line.percentage > 100:
                raise ValidationError(
                    _('Percentage on the Beneficiary Location Breakdown must be '
                      'greater than 0 and at most 100 (got %(pct)s on %(loc)s).',
                      pct=line.percentage,
                      loc=line._location_label() or _('a new row')))

    @api.constrains('province_id', 'district_id', 'sub_district_id', 'village_id')
    def _check_level_hierarchy(self):
        """Each level must be a child of the level above it.

        The view domains already enforce this, but a row can also arrive by
        import or from another module, and a broken chain would silently make
        `location_id` and the overlap check meaningless."""
        for line in self:
            for child, parent, label in (
                (line.district_id, line.province_id, _('District')),
                (line.sub_district_id, line.district_id, _('Sub-district')),
                (line.village_id, line.sub_district_id, _('Village')),
            ):
                if child and child.parent_id != parent:
                    raise ValidationError(
                        _('%(label)s "%(child)s" does not belong to the level '
                          'selected above it. Pick the locations from the top '
                          'down so the chain stays consistent.',
                          label=label, child=line._location_label(child)))
                if child and not parent:
                    raise ValidationError(
                        _('Cannot select a %(label)s without selecting the '
                          'level above it first.', label=label))

    @api.constrains('province_id', 'district_id', 'sub_district_id', 'village_id',
                    'project_id')
    def _check_no_overlapping_locations(self):
        """No two rows may cover the same geography.

        Vientiane Capital at 10% together with a village inside Vientiane
        Capital at 20% would count that village's share twice, so a row whose
        location contains (or equals) another row's is rejected."""
        for project in self.mapped('project_id'):
            chains = [(line, line._location_chain())
                      for line in project.geo_allocation_ids]
            for i, (line_a, chain_a) in enumerate(chains):
                for line_b, chain_b in chains[i + 1:]:
                    shorter, longer = sorted((chain_a, chain_b), key=len)
                    if not shorter or longer[:len(shorter)] != shorter:
                        continue
                    raise ValidationError(
                        _('"%(a)s" and "%(b)s" overlap in the Beneficiary '
                          'Location Breakdown — one contains the other, so '
                          'their shares would be counted twice. Keep one row '
                          'per distinct area.',
                          a=line_a._location_label(),
                          b=line_b._location_label()))


class ProjectBudgetCodeLine(models.Model):
    """Budget codes a project is charged to, each with its share of the cost.

    Optional. One row = one budget code and its percentage of the Total Cost
    Estimate (in-year) or of every year's amount (multi-year). The Budget
    Combinations repeat per budget code: amount = source amount x code %.
    The row with the largest share is mirrored to the project's Budget Code so
    the Annual Procurement Plan and other single-code readers keep working."""
    _name = 'project.budget.code.line'
    _description = 'Project Budget Code Split'
    _order = 'project_id, sequence, id'

    sequence = fields.Integer(default=10)
    project_id = fields.Many2one(
        'project.project', string='Project', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='project_id.currency_id')
    # budget_code_id = fields.Many2one(
    #     'account.account', string='Budget Code', required=True,
    #     domain="[('system_defined', '=', False), "
    #            "('account_type', 'in', ['expense', 'asset_fixed', 'asset_current', 'asset_non_current'])]")
    budget_code_id = fields.Many2one(
        'account.account', string='Budget Code',
        domain="[('system_defined', '=', False)]")
    percentage = fields.Float(string='Percentage (%)', required=True)
    amount = fields.Monetary(string='Amount (LAK)', currency_field='currency_id')

    _sql_constraints = [
        ('project_budget_code_unique', 'unique(project_id, budget_code_id)',
         'A budget code can only appear once per project.'),
    ]

    # Live calculation against the Total Cost Estimate, as on the funding lines.
    @api.onchange('percentage')
    def _onchange_percentage(self):
        total = self.project_id.cost_estimate_total or 0.0
        self.amount = total * (self.percentage or 0.0) / 100.0

    @api.onchange('amount')
    def _onchange_amount(self):
        total = self.project_id.cost_estimate_total or 0.0
        self.percentage = (self.amount / total * 100.0) if total else 0.0
