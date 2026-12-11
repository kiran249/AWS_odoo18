import json
import logging
from lxml import etree
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import formatLang
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)


class ProjectProjectIfmis(models.Model):
    _name = 'project.project'
    _inherit = ['project.project', 'auth.document.mixin']
    _state_from = ["draft", "pending_approval", "approved"]
    # A project can be looked up by its name or its generated Project Code.
    _rec_names_search = ['name', 'project_code']

    # ── Project Code ─────────────────────────────────────────────────────────
    project_code = fields.Char(
        string='Project Code',
        readonly=True,
        copy=False,
        index=True,
        help='Auto-generated on Request Validation.\n'
             'Format: CAT/NAT/TO/ST/SEQ\n'
             'CAT = Category (1 char), NAT = Nature (1 char),\n'
             'TO = Type Output (2 chars), ST = Sub-Type (2 chars),\n'
             'SEQ = Sequence (3 digits)',
    )
    is_contract_enabled = fields.Boolean(string='Enable Contract')
    contract_ids = fields.Many2many(
        comodel_name='purchase.order',
        relation='project_purchase_contract_rel',  # explicit relation table name
        column1='project_id',
        column2='purchase_id',
        string='Contracts',
        domain=[
            ('state', '=', 'purchase'),
        ],
        # A contract may only be linked to one project
        # (_check_contract_eligibility), so it must not follow a duplicate.
        copy=False,
    )

    # ── Section A: System & Audit ─────────────────────────────────────────────
    request_id = fields.Char(
        string='Request ID', copy=False, readonly=True,
        index=True, default=lambda self: _('New'))
    department_id = fields.Many2one(
        'account.analytic.account', string='Organization', tracking=True,
        default=lambda self: self.env.user.segment1_id)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string='Fiscal Year', tracking=True,
        default=lambda self: self.env['account.fiscal.year'].search(
            [('date_from', '<=', fields.Date.today()),
             ('date_to', '>=', fields.Date.today())], limit=1))
    ordinator_id = fields.Many2one(
        'res.users', string='Ordonator',
        compute='_compute_ordinator_id', store=True, readonly=False,
        help="Ordonator of the selected Organization, taken from the "
             "organization's analytic account (inherited from the parent "
             "organization for child units). Editable if needed.")
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        default=lambda self: self.env.company.currency_id.id)
    # Status Field for Tier ValidationError
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
    ], 'Status', default='draft', index=True, copy=False, tracking=True)
    budget_approved = fields.Boolean(
    related='fiscal_year_id.is_budget_approved',
    store=False,
    )

    sub_status_id = fields.Many2one(
        'sub.status',
        string="Sub Status",
        default=lambda self: self._default_sub_status(),
        domain=lambda self: [('model_ids.model', '=', self._name)]
    )
    status_type = fields.Selection(
        related='sub_status_id.status_type', store=False,
        help="Sub-status type; 'edit' indicates approval was restarted.")
    # ── Section B: Basic Project Information ──────────────────────────────────
    project_title = fields.Char(string='Procurement Title', tracking=True, translate=True)
    project_description = fields.Text(string='Project Description', translate=True)
    implementing_agency_id = fields.Many2one(
        'account.analytic.account', string='Implementing Agency')
    funding_source_type = fields.Selection([
        ('single', 'Single Source'),
        ('multiple', 'Multiple Sources'),
    ], string='Funding Source Type', default='single')
    # Careful: this is the Source of Fund analytic segment, despite the
    # name. The organisation behind it is donor_partner_id below.
    funding_agency_id = fields.Many2one(
        'account.analytic.account', string='Funding Source',
        tracking=True)
    # ... and this is the organisation, which the analytic segment only
    # implies ("EARMARKED FUNDS / Multilateral Grants / Asian Development
    # Bank"). Named donor_partner_id rather than funding_agency_id because
    # that name is already taken by the field above, whose label is the
    # other one's meaning.
    donor_partner_id = fields.Many2one(
        'res.partner', string='Funding Agency', tracking=True,
        help="The organisation providing the funds - a development bank, "
             "donor government or agency. Recorded as a party so it can be "
             "reported on and tied to agreements, unlike Donor Reference "
             "which is free text.")
    funding_ratio_ids = fields.One2many(
        'project.funding.ratio', 'project_id', string='Funding Ratios',
        copy=True)
    budget_combination_ids = fields.One2many(
        'project.budget.combination', 'project_id',
        string='Budget Combinations')
    type_of_project = fields.Selection([
        ('in_year', 'In-Year'),
        ('multi_year', 'Multi-Year'),
    ], string='Project Duration', tracking=True,
        help='In-Year or Multi-Year. (Type of Project is the Level 3 '
             'classification under Nature.)')
    opening_date = fields.Date(string='Opening Date', tracking=True)
    closing_date = fields.Date(string='Closing Date', tracking=True)
    non_duplicity_acknowledged = fields.Boolean(
        string='Non-Duplicity Certificate Acknowledged')
    old_project_id = fields.Many2one('project.project', string="Parent Project")
    is_parent = fields.Boolean(
        string="Has Parent Project",
        help="Tick when this project continues an existing one. Parent Project "
             "then becomes available. Never forced: an Extension or Expansion "
             "without a parent is only flagged with a warning.")
    parent_project_warning = fields.Char(
        compute='_compute_parent_project_warning', string='Parent Warning',
        translate=True)

    @api.depends('project_category_type', 'old_project_id')
    def _compute_parent_project_warning(self):
        """Nudge, never block: an Extension or Expansion continues an existing
        project, so one without a Parent Project is usually an oversight — but
        it stays the officer's call, so this only drives a banner."""
        for rec in self:
            if rec.project_category_type in ('extension', 'expansion') \
                    and not rec.old_project_id:
                rec.parent_project_warning = _(
                    "This is a %s project with no Parent Project recorded. "
                    "Tick Has Parent Project and select the project it "
                    "continues, so the link can be traced later.",
                    rec.project_category_id.name or rec.project_category_type)
            else:
                rec.parent_project_warning = False

    # ── Section C: Classification ─────────────────────────────────────────────

    project_category_id = fields.Many2one(
        comodel_name='project.category',
        string='Category',
        tracking=True,
    )
    project_nature_id = fields.Many2one(
        comodel_name='project.nature',
        string='Nature',
        tracking=True,
    )
    project_type_output_id = fields.Many2one(
        comodel_name='project.type.output',
        string='Type of Project',
        tracking=True,
        domain="[('nature_type', 'in', project_type_natures)]",
    )
    project_nature_type = fields.Selection(
        related='project_nature_id.type', string='Nature Type')
    project_type_natures = fields.Json(
        compute='_compute_project_type_natures',
        help='Natures whose Types of Project this project may use.')
    project_sub_type_id = fields.Many2one(
        comodel_name='project.sub.type',
        string='Sub-Type',
        tracking=True,
    )
    sub_plan_classification = fields.Selection([
        ('poverty_reduction', 'Poverty Reduction'),
        ('infrastructure', 'Infrastructure'),
        ('social_development', 'Social Development'),
        ('economic_development', 'Economic Development'),
        ('environment', 'Environment'),
        ('other', 'Other'),
    ], string='Sub-Plan Classification')
    procurement_classification = fields.Selection([
        ('ppp', 'PPP'),
        ('central', 'Central'),
        ('provincial', 'Provincial'),
        ('district', 'District'),
        ('other', 'Other'),
    ], string='Classification')
    procurement_item_classification = fields.Selection([
        ('goods', 'Goods'),
        ('works', 'Works'),
        ('services', 'Services'),
        ('consulting', 'Consulting Services'),
        ('framework', 'Framework Contract'),
        ('non_project', 'Non-Project'),
        ('other', 'Other'),
    ], string='Item Classification')
    beneficiary_ids = fields.Many2many(
        'project.beneficiary',
        'scm_project_beneficiary_rel', 'project_id', 'beneficiary_id',
        string='Project Beneficiaries')
    priority_classification = fields.Selection([
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low'),
    ], string='Priority')

    project_size_id = fields.Many2one(
        'project.size',
        string='Project Size',
        compute='_compute_project_size',
        store=True,
        readonly=True,
    )
    is_extra_budgetary = fields.Boolean(string="Is Off-Budget")
    # Who pays the vendor on an off-budget project. Donor: the donor pays the
    # vendor directly, so the project's bills skip Treasury bill processing
    # (handled in the bill tier definitions).
    payment_type = fields.Selection([
        ('treasury', 'Treasury'),
        ('donor', 'Donor'),
    ], string='Payment Type', tracking=True,
        help="Off-budget projects only. Treasury: the donor's funds are held "
             "at Treasury, which pays the vendor. Donor: the donor pays the "
             "vendor directly, so bills do not go to Treasury bill processing.")

    @api.onchange('is_extra_budgetary')
    def _onchange_extra_budgetary_payment_type(self):
        self.payment_type = 'treasury' if self.is_extra_budgetary else False

    # ── Section D: Financial Details ──────────────────────────────────────────
    cost_estimate_total = fields.Monetary(
        string='Total Cost Estimate (LAK)', currency_field='currency_id', tracking=True)

    # Single source of fund: original currency of the funding agreement
    # (optional; LAK by default). The source covers 100% of the cost, so the
    # LAK amount is the Total Cost Estimate. Multiple sources carry the same
    # fields on each funding line (project.funding.ratio).
    funding_currency_id = fields.Many2one(
        'res.currency', string='Funding Currency',
        default=lambda self: self.env.company.currency_id,
        help="Currency of the funding agreement. Leave LAK for local funds.")
    funding_amount_original = fields.Monetary(
        string='Funding Amount (Currency)', currency_field='funding_currency_id',
        compute='_compute_funding_amount_original', store=True, readonly=False,
        help="Funding agreement amount in its currency. On a foreign currency, "
             "entering it sets the Total Cost Estimate (amount x rate).")
    funding_exchange_rate = fields.Float(
        string='Funding Rate', digits=(16, 6), default=1.0,
        help="LAK for 1 unit of the funding currency, from the system currency "
             "rates (Accounting > Configuration > Currencies).")

    def _funding_is_foreign(self):
        return bool(self.funding_currency_id) and \
            self.funding_currency_id != self.env.company.currency_id

    # Not on the rate: a rate change keeps the agreement amount and moves the
    # LAK cost (onchange below).
    @api.depends('cost_estimate_total', 'funding_currency_id')
    def _compute_funding_amount_original(self):
        for rec in self:
            rate = rec.funding_exchange_rate if rec._funding_is_foreign() else 1.0
            rec.funding_amount_original = (rec.cost_estimate_total or 0.0) / (rate or 1.0)

    @api.onchange('funding_currency_id')
    def _onchange_funding_currency(self):
        company = self.env.company
        if self._funding_is_foreign():
            self.funding_exchange_rate = self.funding_currency_id._convert(
                1.0, company.currency_id, company,
                fields.Date.context_today(self), round=False)
        else:
            self.funding_exchange_rate = 1.0

    # The Total Cost Estimate is always typed by hand; the funding currency
    # never writes back to it.
    financial_approval_inyear = fields.Monetary(
        string='Financial Approval – Current Year', currency_field='currency_id')
    first_year_amount = fields.Monetary(
        string='First-Year Amount', currency_field='currency_id')
    # Bill lines carrying this project's analytic account. A real relation is
    # what makes the totals below storable: without it the ORM has nothing to
    # invalidate on when a bill is posted or a payment reconciled.
    bill_line_ids = fields.One2many(
        'account.move.line', 'tbip_project_id',
        string='Bill Lines', copy=False)
    billed_amount = fields.Monetary(
        string='Billed Amount', currency_field='currency_id',
        compute='_compute_billing_amounts', store=True)
    payments_made = fields.Monetary(
        string='Payments Made', currency_field='currency_id',
        compute='_compute_billing_amounts', store=True)
    payments_pending = fields.Monetary(
        string='Pending Payments', currency_field='currency_id',
        compute='_compute_pending_payments', store=True)
    # Closing a project whose vendor is not fully paid: the cost already
    # incurred but not yet billed/paid is typed in by hand (Teshale,
    # 14-NOV-2026). Shown only when the Sub Status is Closed.
    sub_status_type = fields.Selection(
        related='sub_status_id.status_type', string='Sub Status Type')
    arrears_cost = fields.Monetary(
        string='Arrears Cost', currency_field='currency_id', tracking=True,
        help="Cost incurred on a closed project but not yet billed or paid "
             "(e.g. the supplier finished the work and is still owed).")
    total_actual_cost = fields.Monetary(
        string='Total Actual Cost', currency_field='currency_id',
        compute='_compute_total_actual_cost',
        help="Billed Amount + Arrears Cost.")

    @api.depends('billed_amount', 'arrears_cost')
    def _compute_total_actual_cost(self):
        for rec in self:
            rec.total_actual_cost = (rec.billed_amount or 0.0) + (rec.arrears_cost or 0.0)

    @api.constrains('arrears_cost', 'cost_estimate_total')
    def _check_arrears_cost(self):
        """Arrears can't be negative, and once entered, Billed + Arrears can't
        exceed the Total Cost Estimate. Only checked when arrears are entered,
        so posting a bill is never blocked by this rule."""
        for rec in self:
            arrears = rec.arrears_cost or 0.0
            if arrears < 0:
                raise ValidationError(_("Arrears Cost cannot be negative."))
            if not arrears:
                continue
            total = (rec.billed_amount or 0.0) + arrears
            estimate = rec.cost_estimate_total or 0.0
            if rec.currency_id.compare_amounts(total, estimate) > 0:
                raise ValidationError(_(
                    "Total Actual Cost (%(total)s = Billed %(billed)s + Arrears "
                    "%(arrears)s) cannot be more than the Total Cost Estimate "
                    "(%(estimate)s). Please reduce the Arrears Cost.",
                    total=formatLang(self.env, total, currency_obj=rec.currency_id),
                    billed=formatLang(self.env, rec.billed_amount or 0.0, currency_obj=rec.currency_id),
                    arrears=formatLang(self.env, arrears, currency_obj=rec.currency_id),
                    estimate=formatLang(self.env, estimate, currency_obj=rec.currency_id)))
    vendor_bill_count = fields.Integer(
        compute='_compute_billing_amounts', store=True)
    posted_bill_count = fields.Integer(
        compute='_compute_billing_amounts', store=True)
    payment_count = fields.Integer(
        compute='_compute_billing_amounts', store=True)
    # Stat-button captions. The statinfo widget takes its label from a char
    # field, which is how the record count rides along under the amount.
    # Display only, so computed separately and left unstored.
    vendor_bill_label = fields.Char(
        compute='_compute_billing_labels', store=False, translate=True)
    payment_label = fields.Char(
        compute='_compute_billing_labels', store=False, translate=True)
    final_project_cost = fields.Monetary(
        string='Final Project Cost (Post-Tender)', currency_field='currency_id',
        compute='_compute_contract_totals', store=True, readonly=True)
    year_breakdown_ids = fields.One2many(
        'project.year.line', 'project_id', string='Year-Wise Cost Breakdown',
        copy=True)

    # ── Section E: Budget Details ─────────────────────────────────────────────
    # budget_code_id = fields.Many2one('account.account', string='Budget Code', domain="[('system_defined', '=', False), "
    #        "('account_type', 'in', ['expense', 'asset_fixed', 'asset_current', 'asset_non_current'])]")
    budget_code_id = fields.Many2one( 'account.account', string='Budget Code',    domain="[('system_defined', '=', False)]")
    # Optional split across several budget codes. When filled, the largest
    # share is mirrored to budget_code_id (read by the procurement plan).
    budget_code_line_ids = fields.One2many(
        'project.budget.code.line', 'project_id', string='Budget Codes',
        copy=True)
    funding_source_domain = fields.Json(
        compute='_compute_funding_source_domain',
        store=False,
    )

    @api.depends('is_extra_budgetary', 'project_funding_plan_id')
    def _compute_funding_source_domain(self):
        """Funding sources offered to the project.

        Always fenced to the Source of Fund plan. When the project is flagged
        Is Off-Budget, it is narrowed further to accounts carrying the
        Off Budget flag that tbip_budget_control already defines, so an
        off-budget project cannot draw on an ordinary budgetary source."""
        for rec in self:
            domain = []
            if rec.project_funding_plan_id:
                domain.append(('plan_id', '=', rec.project_funding_plan_id.id))
            if rec.is_extra_budgetary:
                domain.append(('off_budget', '=', True))
            rec.funding_source_domain = domain

    procurement_plan_domain = fields.Json(
        compute='_compute_procurement_plan_domain',
        store=False,
    )
    is_adhoc = fields.Boolean(
        string='Ad Hoc Project', default=False, copy=False,
        help="Created directly from an Annual Procurement Plan before project approval."
    )
    adhoc_plan_line_id = fields.Many2one(
        'procurement.plan.line',
        string='Originating Plan Line',
        copy=False,
    )
    # Every plan line pointing at this project, by either route: Source
    # Project on an existing project, or Ad Hoc Project for one registered
    # from the plan. Needed so the reference below can be derived rather
    # than stamped.
    procurement_plan_line_ids = fields.One2many(
        'procurement.plan.line', 'project_ref_id',
        string='Procurement Plan Lines')
    adhoc_plan_line_ids = fields.One2many(
        'procurement.plan.line', 'adhoc_project_id',
        string='Ad Hoc Plan Lines')

    procurement_plan_id = fields.Many2one(
        'procurement.plan', string='Procurement Plan Reference',
        compute='_compute_procurement_plan_id', store=True, readonly=True,
        help="The Annual Procurement Plan referencing this project. Derived "
             "from the plan lines rather than typed here, so it cannot name "
             "a plan that no longer points at the project - after a revision, "
             "a deleted line, or a line moved to another project.")

    @api.depends('procurement_plan_line_ids.plan_id',
                 'procurement_plan_line_ids.active',
                 'adhoc_plan_line_ids.plan_id',
                 'adhoc_plan_line_ids.active')
    def _compute_procurement_plan_id(self):
        """The live plan that references this project.

        Read from the lines instead of being written by them. A stamped value
        went stale in three ways: a second plan silently overwrote the first,
        a revision left the project pointing at the archived original (Source
        Project is copy=False, so the new revision's lines carry no project),
        and deleting a line left the reference behind.

        Where several plans qualify the newest wins, which is a placeholder:
        a project appearing in more than one year's plan is exactly the case
        still to be settled with Teshale, and the honest field for it is a
        One2many, not this.
        """
        for rec in self:
            lines = (rec.procurement_plan_line_ids | rec.adhoc_plan_line_ids)
            plans = lines.filtered('active').mapped('plan_id').filtered(
                lambda p: p.active)
            rec.procurement_plan_id = plans.sorted('id', reverse=True)[:1]

    # domain = [('state', '=', 'approved')])
    admin_approval_number = fields.Char(string='Administrative Approval Number')
    # Calendar date of administrative approval. Not tied to a fiscal year:
    # a project may have been approved before the first fiscal year set up in
    # the system. Replaces approval_fiscal_year_id (kept for older records).
    approval_date = fields.Date(
        string='Approval Date', tracking=True,
        help="Date the project was administratively approved. Its year goes "
             "into the project code.")
    approval_fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Approval Year (old)',
        help="The fiscal year in which the project was administratively "
             "approved. The project code - and so the project analytic "
             "segment - carries this year, not the fiscal year the project "
             "happens to be registered in.",
    )
    available_budget_balance = fields.Monetary(
        string='Available Budget Balance', currency_field='currency_id',
        compute='_compute_available_budget_balance', copy=False,
        help="Total approved budget across the project's Budget Combinations "
             "(available once the fiscal year budget is approved).")
    fiscal_year_budget_approved = fields.Boolean(
        related='fiscal_year_id.is_budget_approved', string='Budget Approved')

    # ── Section F: Program Linkage ────────────────────────────────────────────
    is_part_of_program = fields.Boolean(string='Part of a Program?')
    program_id = fields.Many2one(
        'account.analytic.account', string='Program Code / ID')
    program_name = fields.Char(
        string='Program Name', related='program_id.name', readonly=True, translate=True)

    # ── Section G: Asset & Geo-Location ──────────────────────────────────────
    project_category_type = fields.Selection(
        related='project_category_id.type',
        string='Category Type',
        store=False,
    )
    # ── Asset Details: commented out with the tbip_account_asset_management
    # dependency, dropped so the asset modules can be reworked independently.
    # Restore together with the view block in project_views.xml and the
    # depends entry in __manifest__.py.
#     is_asset_maintenance = fields.Boolean(
#         compute='_compute_is_asset_maintenance', store=True)
#     asset_category_id = fields.Many2one(
#         'account.asset.group',
#         string='Asset Category',
#     )
#     asset_sub_category_id = fields.Many2one(
#         'account.asset.group',
#         string='Asset Sub-Category',
#     )
#     asset_id = fields.Many2one(
#         'account.asset',
#         string='Asset ID / Reference',
#     )
#     asset_domain = fields.Json(compute='_compute_asset_domain', store=False)
#     asset_sub_category_domain = fields.Json(compute='_compute_asset_sub_category_domain', store=False)
    geo_location_type = fields.Selection([
        ('single', 'Single Location'),
        ('multiple', 'Multiple Locations'),
    ], string='Location Type', default='single', required=True,
        help="Single: the project benefits one area — the Physical Project "
             "Location below, allocated 100% of the cost. Multiple: the "
             "Physical Project Location becomes the default used for the "
             "Geo-Location analytic segment, and the Beneficiary Location "
             "Breakdown splits the cost across the areas that benefit.")
    province_id = fields.Many2one(
        'account.analytic.account', string='Province')
    district_id = fields.Many2one(
        'account.analytic.account', string='District')
    sub_district_id = fields.Many2one(
        'account.analytic.account', string='Sub-district')
    village_id = fields.Many2one(
        'account.analytic.account', string='Village')
    geo_allocation_ids = fields.One2many(
        'project.geo.allocation', 'project_id',
        string='Beneficiary Location Breakdown',
        help="How the Total Cost Estimate is shared across the locations that "
             "receive the project's benefits. In Multiple Locations the row "
             "flagged Budget also supplies the Geo-Location analytic segment; "
             "in Single Location that comes from the Physical Project Location "
             "above and this is auto-maintained as one 100% row.",
        copy=True)

    # ── SCM.P06: From Existing Contract ──────────────────────────────────────
    from_contract = fields.Boolean(string='Created from Contract', readonly=True)
    contract_ref = fields.Char(string='Contract Reference / ID', readonly=True, copy=False)

    # ── Segment plan IDs from company settings (used as view domains) ─────────
    project_org_plan_id = fields.Many2one(
        'account.analytic.plan', compute='_compute_segment_plans')
    project_programme_plan_id = fields.Many2one(
        'account.analytic.plan', compute='_compute_segment_plans')
    project_geo_plan_id = fields.Many2one(
        'account.analytic.plan', compute='_compute_segment_plans')
    project_funding_plan_id = fields.Many2one(
        'account.analytic.plan', compute='_compute_segment_plans')
    segment_config_warning = fields.Char(
        compute='_compute_segment_plans', string='Segment Config Warning', translate=True)

    # ─────────────────────────────────────────────────────────────────────────
    is_restarted = fields.Boolean()
    # ─────────────────────────────────────────────────────────────────────────
    # Computed
    # ─────────────────────────────────────────────────────────────────────────

    def _compute_segment_plans(self):
        company = self.env.company
        missing = []
        if not company.project_org_plan_id:
            missing.append('Organisation')
        if not company.project_programme_plan_id:
            missing.append('Programme')
        if not company.project_geo_plan_id:
            missing.append('Geo-Location')
        if not company.project_funding_plan_id:
            missing.append('Source of Fund')
        warning = (
            'Analytic segment plans are not fully configured. '
            'Go to Settings → Capital Projects to set: %s.' % ', '.join(missing)
        ) if missing else False

        for rec in self:
            rec.project_org_plan_id = company.project_org_plan_id
            rec.project_programme_plan_id = company.project_programme_plan_id
            rec.project_geo_plan_id = company.project_geo_plan_id
            rec.project_funding_plan_id = company.project_funding_plan_id
            rec.segment_config_warning = warning


    @api.depends('cost_estimate_total')
    def _compute_project_size(self):
        sizes = self.env['project.size'].search([('active', '=', True)], order='min_amount asc')
        for rec in self:
            total = rec.cost_estimate_total or 0.0
            matched = self.env['project.size']
            for size in sizes:
                if total >= size.min_amount and (not size.max_amount or total < size.max_amount):
                    matched = size
                    break
            rec.project_size_id = matched

    # @api.depends('project_category_id')
    # def _compute_is_asset_maintenance(self):
    #     asset_cats = {'maintenance', 'extension', 'expansion', 'repair'}
    #     for rec in self:
    #         rec.is_asset_maintenance = rec.project_category in asset_cats

#     @api.depends('project_category_id', 'project_category_id.type')
#     def _compute_is_asset_maintenance(self):
#         for rec in self:
#             rec.is_asset_maintenance = (
#                 rec.project_category_id.type in ('maintenance', 'repair')
#                 if rec.project_category_id else False
#             )
#
#     @api.depends('asset_sub_category_id')
#     def _compute_asset_domain(self):
#         for rec in self:
#             if not rec.asset_sub_category_id:
#                 rec.asset_domain = [('id', '=', False)]
#                 continue
#
#             all_ids = []
#             queue = rec.asset_sub_category_id
#             while queue:
#                 all_ids.extend(queue.ids)
#                 queue = queue.mapped('child_ids')
#             rec.asset_domain = [('group_ids', 'in', all_ids)]
#
#     @api.depends('asset_category_id')
#     def _compute_asset_sub_category_domain(self):
#         for rec in self:
#             if not rec.asset_category_id:
#                 rec.asset_sub_category_domain = [('id', '=', False)]
#                 continue
#             all_ids = []
#             queue = rec.asset_category_id.child_ids
#             while queue:
#                 all_ids.extend(queue.ids)
#                 queue = queue.mapped('child_ids')
#             rec.asset_sub_category_domain = (
#                 [('id', 'in', all_ids)] if all_ids else [('id', '=', False)]
#             )



    @api.onchange('is_parent')
    def _onchange_is_parent_clear_parent(self):
        """Unticking the gate drops the parent, so 'no parent' is never left
        holding a stale project. Editable in every category (never readonly),
        so the value is always submitted on save."""
        if not self.is_parent:
            self.old_project_id = False

    @api.depends('project_nature_id.type')
    def _compute_project_type_natures(self):
        """Capital -> Capital types only, Non-Capital -> Non-Capital types
        only, Hybrid / Other (or no Nature yet) -> every type."""
        for rec in self:
            nature = rec.project_nature_id.type
            if nature in ('capital', 'non_capital'):
                rec.project_type_natures = [nature]
            else:
                rec.project_type_natures = ['capital', 'non_capital', False]

    @api.onchange('project_nature_id')
    def _onchange_nature_clear_type(self):
        """Drop a Type of Project that the new Nature does not allow."""
        allowed = self.project_type_natures or []
        if self.project_type_output_id \
                and self.project_type_output_id.nature_type not in allowed:
            self.project_type_output_id = False

    @api.constrains('project_nature_id', 'project_type_output_id')
    def _check_type_matches_nature(self):
        for rec in self:
            nature = rec.project_nature_id.type
            type_nature = rec.project_type_output_id.nature_type
            if nature in ('capital', 'non_capital') and rec.project_type_output_id \
                    and type_nature != nature:
                raise ValidationError(_(
                    "Type of Project '%(type)s' cannot be used with Nature "
                    "'%(nature)s'. Pick a %(nature)s type, or set the Nature "
                    "to Hybrid.",
                    type=rec.project_type_output_id.name,
                    nature=rec.project_nature_id.name))

    @api.onchange('project_category_id')
    def _onchange_category_clear_parent(self):
        """A New project has no predecessor, so drop any parent carried over
        from a previous category choice. Every other category may keep one."""
        cat_type = self.project_category_id.type if self.project_category_id else False
        if cat_type == 'new':
            self.old_project_id = False

    def _get_geo_segment(self):
        """The project's Geo-Location analytic segment.

        Single Location: the deepest level chosen in the Physical Project
        Location header (Village > Sub-district > District > Province).

        Multiple Locations: the breakdown row flagged as the budget location,
        and nothing if no row is flagged. Benefits are shared across every
        row, but the budget is matched against one segment, and which one is
        a decision rather than something to infer from the percentages."""
        self.ensure_one()
        if self.geo_location_type == 'multiple':
            # Explicit only. With no row flagged the breakdown is just
            # information about who benefits where - it is the tick that
            # links a location to the budget, so nothing is inferred from
            # the percentages.
            flagged = self.geo_allocation_ids.filtered('is_budget_location')[:1]
            return flagged.location_id if flagged else \
                self.env['account.analytic.account']
        return (
            self.village_id
            or self.sub_district_id
            or self.district_id
            or self.province_id
        )

    def _apply_budget_location_flag(self):
        """Keep at most one breakdown row flagged as the budget location.

        Never ticks a row by itself: an unflagged breakdown means the split
        is informational, and inventing a budget location from the largest
        share would quietly attach a budget to a location nobody chose.
        Where several arrive flagged - an import, or a tick the onchange
        never saw - the largest share wins, matching what the form does.
        """
        for rec in self:
            rows = rec.geo_allocation_ids
            if rec.geo_location_type != 'multiple' or not rows:
                continue
            flagged = rows.filtered('is_budget_location')
            if len(flagged) <= 1:
                continue
            keep = flagged.sorted(
                key=lambda r: r.percentage or 0.0, reverse=True)[:1]
            (flagged - keep).write({'is_budget_location': False})

    @api.onchange('geo_allocation_ids')
    def _onchange_single_budget_location(self):
        """Make the Budget column behave like a radio.

        Lives on the project, not the line: an onchange on a child record
        cannot reliably clear its siblings, because only changes to the
        record itself are returned to the form.

        Which row was just pressed is read from budget_location_seen, the
        state this onchange left behind last time - not from _origin, which
        reports the saved row and so goes stale the moment anything is
        toggled in an unsaved form.
        """
        for rec in self:
            rows = rec.geo_allocation_ids
            flagged = rows.filtered('is_budget_location')
            if len(flagged) > 1:
                newly = flagged.filtered(lambda r: not r.budget_location_seen)
                keep = newly[:1] or flagged[:1]
                (flagged - keep).update({'is_budget_location': False})
            # Snapshot for the next pass, after any clearing above.
            for row in rows:
                row.budget_location_seen = row.is_budget_location

    def _get_required_budget_segments(self, source_of_fund=None):
        """Analytic segments a distribution line must carry to match this project:
        Organization, Program, Geo-Location and Source of Fund. Pass
        source_of_fund to match a specific funding line (co-financing); otherwise
        the project's single Source of Fund is used."""
        self.ensure_one()
        segments = self.env['account.analytic.account']
        source = source_of_fund if source_of_fund is not None else self.funding_agency_id
        for account in (
            self.department_id,          # Organization
            self.program_id,             # Program
            self._get_geo_segment(),     # Geo-Location (deepest location)
            source,                      # Source of Fund
        ):
            if account:
                segments |= account
        return segments

    def _get_budget_combinations(self):
        """The project's budget combinations, one per source of fund.

        Single source -> one combination; multiple (co-financing) -> one per
        funding ratio line. Organization / Program / Geo-Location / Budget Code
        are the project's own on every row; only the Source of Fund (and its
        amount/percentage) varies."""
        self.ensure_one()
        base = {
            'account_id': self.account_id.id,          # Project (Segment 6)
            'department_id': self.department_id.id,
            'program_id': self.program_id.id,
        }
        # Budget-code split as (budget_code_id, percentage) tuples; one 100%
        # row with the header budget code when no split is entered.
        if self.budget_code_line_ids:
            codes = [(cl.budget_code_id.id, cl.percentage)
                     for cl in self.budget_code_line_ids]
        else:
            codes = [(self.budget_code_id.id, 100.0)]
        # Source-of-fund split as (funding_agency_id, percentage, amount) tuples.
        # 'amount' is the in-year amount; for multi-year the amount is recomputed
        # per fiscal year (the same source % applies across all years).
        if self.funding_source_type == 'multiple' and self.funding_ratio_ids:
            sources = [(fr.funding_agency_id.id, fr.percentage, fr.amount)
                       for fr in self.funding_ratio_ids]
        elif self.funding_agency_id:
            sources = [(self.funding_agency_id.id, 100.0,
                        self.cost_estimate_total)]
        else:
            # No source of fund yet -> a placeholder row so the table is never
            # empty.
            sources = [(False, 100.0, self.cost_estimate_total)]

        combos = []
        if self.type_of_project == 'multi_year' and self.year_breakdown_ids:
            # One row per (fiscal year x source of fund). Within each year the
            # amount is split by the source %: amount = year_amount * source_%.
            for yl in self.year_breakdown_ids:
                for src_id, pct, _amount in sources:
                    for code_id, code_pct in codes:
                        share = (pct or 0.0) * (code_pct or 0.0) / 100.0
                        combos.append(dict(
                            base,
                            funding_agency_id=src_id,
                            budget_code_id=code_id,
                            fiscal_year_id=yl.fiscal_year_id.id,
                            percentage=share,
                            amount=(yl.amount or 0.0) * share / 100.0,
                        ))
        else:
            # In-Year: one row per source of fund (unchanged), FY = project FY.
            for src_id, pct, amount in sources:
                for code_id, code_pct in codes:
                    combos.append(dict(
                        base,
                        funding_agency_id=src_id,
                        budget_code_id=code_id,
                        fiscal_year_id=self.fiscal_year_id.id,
                        percentage=(pct or 0.0) * (code_pct or 0.0) / 100.0,
                        amount=(amount or 0.0) * (code_pct or 0.0) / 100.0,
                    ))
        # Geo-Location: every row above is split across the project's
        # locations by their percentage.
        result = []
        for geo_id, geo_pct in self._get_geo_splits():
            for combo in combos:
                result.append(dict(
                    combo,
                    geo_segment_id=geo_id,
                    percentage=(combo['percentage'] or 0.0) * geo_pct / 100.0,
                    amount=(combo['amount'] or 0.0) * geo_pct / 100.0,
                ))
        return result

    def _get_geo_splits(self):
        """(geo-location id, percentage) pairs the budget combinations are
        split across.

        Single Location: the header location, 100%.
        Multiple Locations: the row flagged as budget location takes 100%;
        with no row flagged every location row is used with its own
        percentage (e.g. 60% Luangprabang / 40% Vientiane)."""
        self.ensure_one()
        if self.geo_location_type == 'multiple' and self.geo_allocation_ids:
            flagged = self.geo_allocation_ids.filtered('is_budget_location')[:1]
            if flagged:
                return [(flagged.location_id.id, 100.0)]
            return [(row.location_id.id, row.percentage or 0.0)
                    for row in self.geo_allocation_ids]
        return [(self._get_geo_segment().id, 100.0)]

    # Header fields that define the combination(s); a change to any of these
    # rebuilds the Budget Combinations rows.
    _COMBO_TRIGGER_FIELDS = (
        'account_id', 'department_id', 'program_id', 'budget_code_id',
        'budget_code_line_ids', 'cost_estimate_total',
        'village_id', 'sub_district_id', 'district_id', 'province_id',
        'geo_allocation_ids',
        'funding_source_type', 'funding_agency_id', 'funding_ratio_ids',
        'type_of_project', 'fiscal_year_id', 'year_breakdown_ids')

    def _rebuild_budget_combinations(self):
        """(Re)build the read-only Budget Combinations rows from the current
        combination + funding sources. Approved amounts are (re)fetched only via
        the Fetch Balance button, so they are reset here."""
        for rec in self:
            rec.budget_combination_ids = [(5, 0, 0)] + [
                (0, 0, combo) for combo in rec._get_budget_combinations()]

    @api.onchange(*_COMBO_TRIGGER_FIELDS)
    def _onchange_build_budget_combinations(self):
        """Build the table live as the user fills in the combination: pick an
        organization -> a row appears; add the program, geo-location, budget code
        and source of fund -> they fill in; a second source of fund adds a row."""
        self._rebuild_budget_combinations()

    @api.depends('budget_combination_ids.approved_amount')
    def _compute_available_budget_balance(self):
        for rec in self:
            rec.available_budget_balance = sum(
                rec.budget_combination_ids.mapped('approved_amount'))

    @api.onchange('cost_estimate_total')
    def _onchange_cost_estimate_funding(self):
        """Keep the funding split in sync: when the Total Cost Estimate changes,
        recompute each funding line's amount from its percentage. (Editing a
        line's percentage or amount still recalculates the other on the line
        itself.)"""
        total = self.cost_estimate_total or 0.0
        for line in self.funding_ratio_ids:
            line.amount = total * (line.percentage or 0.0) / 100.0
        for line in self.geo_allocation_ids:
            line.amount = total * (line.percentage or 0.0) / 100.0
        for line in self.budget_code_line_ids:
            line.amount = total * (line.percentage or 0.0) / 100.0

    @api.onchange('budget_code_line_ids')
    def _onchange_budget_code_lines(self):
        """A newly added budget code (0%) spreads the cost equally across all
        codes; the user then adjusts the split (e.g. 50/50 -> 80/20). The code
        with the largest share is mirrored to Budget Code."""
        lines = self.budget_code_line_ids
        if not lines:
            self.budget_code_id = False
            return
        total = self.cost_estimate_total or 0.0
        if any(not l.percentage for l in lines):
            share = round(100.0 / len(lines), 2)
            for i, line in enumerate(lines):
                # The last row takes the rounding remainder so the total is 100.
                line.percentage = (100.0 - share * (len(lines) - 1)
                                   if i == len(lines) - 1 else share)
                line.amount = total * line.percentage / 100.0
        main = lines.sorted(lambda l: l.percentage or 0.0, reverse=True)[:1]
        if main.budget_code_id:
            self.budget_code_id = main.budget_code_id

    @api.onchange('geo_location_type', 'province_id', 'district_id',
                  'sub_district_id', 'village_id', 'cost_estimate_total')
    def _onchange_sync_single_geo_allocation(self):
        """In Single Location mode the breakdown mirrors the header: one row at
        100% of the Total Cost Estimate.

        Only the non-destructive case runs here — an empty table, or a single
        row that is already this project's own. Collapsing several hand-entered
        rows into one destroys the user's work, so that is deferred to save
        (_apply_single_geo_allocation): toggling Location Type back and forth to
        look at it costs nothing, and the rows stay on screen until committed.

        Kept as real rows (instead of hiding the table) so reports over the
        breakdown behave the same for single- and multi-location projects."""
        for rec in self:
            if rec.geo_location_type != 'single':
                continue
            if len(rec.geo_allocation_ids) > 1:
                continue
            if not rec.province_id:
                rec.geo_allocation_ids = [(5, 0, 0)]
                continue
            rec.geo_allocation_ids = [(5, 0, 0), (0, 0, {
                'province_id': rec.province_id.id,
                'district_id': rec.district_id.id,
                'sub_district_id': rec.sub_district_id.id,
                'village_id': rec.village_id.id,
                'percentage': 100.0,
                'amount': rec.cost_estimate_total or 0.0,
            })]

    def _geo_single_row_vals(self):
        """The one row the breakdown holds while Location Type is Single."""
        self.ensure_one()
        return {
            'project_id': self.id,
            'province_id': self.province_id.id,
            'district_id': self.district_id.id,
            'sub_district_id': self.sub_district_id.id,
            'village_id': self.village_id.id,
            'percentage': 100.0,
            'amount': self.cost_estimate_total or 0.0,
        }

    def _apply_single_geo_allocation(self):
        """Collapse the breakdown to the single 100% header row on save.

        This is the destructive half of the Single Location sync, kept out of
        the onchange so hand-entered rows survive until the record is actually
        committed. Goes through the line model rather than the One2many so it
        does not re-enter project write()."""
        Allocation = self.env['project.geo.allocation']
        for rec in self:
            if rec.geo_location_type != 'single':
                continue
            rows = rec.geo_allocation_ids
            if not rec.province_id:
                if rows:
                    rows.unlink()
                continue
            if len(rows) == 1 and (
                rows.province_id == rec.province_id
                and rows.district_id == rec.district_id
                and rows.sub_district_id == rec.sub_district_id
                and rows.village_id == rec.village_id
                and float_compare(rows.percentage, 100.0, precision_digits=2) == 0
                and float_compare(rows.amount, rec.cost_estimate_total or 0.0,
                                  precision_digits=2) == 0
            ):
                continue
            rows.unlink()
            Allocation.create(rec._geo_single_row_vals())

    def _get_budget_distribution_line(self, source_of_fund=None,
                                      fiscal_year=None, budget_code=None):
        """Return the approved Expenditure Distribution line
        (budget.distribution.t1.line) matching this project's budget code,
        fiscal year and analytic segments; empty recordset if none (e.g. the
        project is prepared before the budget exists).

        fiscal_year: the fiscal year to match against. For multi-year projects
        each budget combination is fenced to its own fiscal year (the same
        segments repeat across years, so without this fence the fetch could pick
        another year's budget). Falls back to the project's fiscal year."""
        self.ensure_one()
        Line = self.env['budget.distribution.t1.line']
        fy = fiscal_year or self.fiscal_year_id
        code = budget_code or self.budget_code_id
        if not fy or not code:
            return Line
        # Budget Code is matched here (exact): only budget lines whose account is
        # this project's budget code, for the approved distribution of the fiscal
        # year, qualify.
        candidates = Line.search([
            ('account_id', '=', code.id),
            ('distribution_id.fiscal_year_id', '=', fy.id),
            ('distribution_id.state', '=', 'approved'),
        ])
        if not candidates:
            return Line
        source = source_of_fund if source_of_fund is not None else self.funding_agency_id
        geo = self._get_geo_segment()
        # Organization and Source of Fund are mandatory: without them there is
        # nothing to match against, so the combination has no budget (0).
        if not self.department_id or not source:
            return Line

        # Same position-independent subset match as the procurement plan lines
        # (which works): Organization + Source of Fund are mandatory; Program and
        # Geo-Location are matched only when the project has them set. Compared by
        # analytic-account id in any segment slot, so it is independent of which
        # segment column the budget uses and of company analytic-plan config.
        required_ids = {
            s.id for s in (self.department_id, self.program_id, geo, source) if s
        }

        def _segs(line):
            return {line['segment%d' % i].id
                    for i in range(1, 11) if line['segment%d' % i]}

        for l in candidates:
            _logger.info(
                "[BUDGET-MATCH] project=%s line=%s line_segs=%s required=%s "
                "subset=%s", self.id, l.id, _segs(l), required_ids,
                required_ids <= _segs(l))
        matching = candidates.filtered(lambda l: required_ids <= _segs(l))
        best = matching.sorted(
            key=lambda l: l.approved_budget or 0.0, reverse=True)[:1]
        _logger.info(
            "[BUDGET-MATCH] project=%s dept=%s program=%s geo=%s source=%s "
            "code=%s fy=%s candidates=%s -> matched line=%s approved=%s",
            self.id, self.department_id.id, self.program_id.id, geo.id,
            source.id, code.id, fy.id,
            len(candidates), best.id, best.approved_budget if best else 0.0)
        return best

    def action_fetch_budget(self):
        """Fill the Available Budget on the existing Budget Combination rows.

        This ONLY fetches the approved budget per row (each source of fund
        matched to its own distribution line - exact match, no summation). It
        does not rebuild or clear the rows; the total Available Budget Balance
        recomputes from the rows."""
        AAA = self.env['account.analytic.account']
        for rec in self:
            # Rebuild if the rows are missing, or if the analytic account now
            # exists but the stored rows predate it (Project column blank) -
            # self-heals projects approved before the combos carried segment6.
            needs_rebuild = not rec.budget_combination_ids or (
                rec.account_id and any(
                    not row.account_id for row in rec.budget_combination_ids))
            if needs_rebuild:
                rec.with_context(
                    _skip_combo_rebuild=True)._rebuild_budget_combinations()
            for row in rec.budget_combination_ids:
                approved = 0.0
                # Fence each combination to its own fiscal year (multi-year);
                # fall back to the project fiscal year for in-year/legacy rows.
                fy = row.fiscal_year_id or rec.fiscal_year_id
                budget_ok = bool(fy and fy.is_budget_approved)
                if budget_ok:
                    source = row.funding_agency_id or AAA
                    line = rec._get_budget_distribution_line(
                        source, fy, row.budget_code_id or None)
                    approved = line.approved_budget if line else 0.0
                row.approved_amount = approved
        return True

    # @api.depends('fiscal_year_id', 'department_id', 'budget_code_id', 'account_id')
    # def _compute_available_budget_balance(self):
    #     BudgetDetail = self.env['budget.statement.expenditure.detail']
    #     for record in self:
    #         if not record.fiscal_year_id:
    #             record.available_budget_balance = 0.0
    #             continue
    #
    #         matching_statements = self.env['budget.statement'].search([
    #             ('fiscal_year_id', '=', record.fiscal_year_id.id),
    #         ])
    #
    #         if not matching_statements:
    #             record.available_budget_balance = 0.0
    #             continue
    #
    #         domain = [('statement_id', 'in', matching_statements.ids)]
    #
    #         if record.department_id:
    #             domain.append(('segment1', '=', record.department_id.id))
    #         if record.budget_code_id:
    #             domain.append(('account_id', '=', record.budget_code_id.id))
    #         if record.account_id:
    #             domain.append(('segment6', '=', record.account_id.id))
    #
    #         matching_details = BudgetDetail.search(domain)
    #         record.available_budget_balance = sum(matching_details.mapped('current_amount'))

    # Bill states that count as live for the project. tbip_account_move_tier_validation
    # inserts pending_approval and approved between draft and posted.
    _BILL_LIVE_STATES = ['draft', 'pending_approval', 'approved', 'posted']

    def _get_project_bill_lines(self, states=None):
        """Return move lines for vendor bills linked to this project's analytic account."""
        self.ensure_one()
        if not self.account_id:
            return self.env['account.move.line']
        domain = [
            ('move_id.move_type', 'in', ['in_invoice', 'in_refund']),
            ('analytic_distribution', 'in', self.account_id.ids),
        ]
        if states:
            domain.append(('parent_state', 'in', states))
        else:
            # Every live state, so a bill part-way through tier validation is
            # never invisible on the project. Only cancelled bills drop out.
            domain.append(('parent_state', 'in', self._BILL_LIVE_STATES))
        return self.env['account.move.line'].search(domain)

    @api.depends('contract_ids', 'contract_ids.amount_total')
    def _compute_contract_totals(self):
        for rec in self:
            rec.final_project_cost = sum(rec.contract_ids.mapped('amount_total'))

    @api.depends('account_id',
                 'bill_line_ids.parent_state',
                 'bill_line_ids.move_id.move_type',
                 'bill_line_ids.move_id.amount_total',
                 'bill_line_ids.move_id.amount_residual')
    def _compute_billing_amounts(self):
        """Bills show in every live state; money only counts once posted.

        A bill in draft or mid-approval is a real document the officer needs to
        see, but it carries no journal entry, so it contributes nothing to the
        billed or paid figures.

        The dependency chain runs through bill_line_ids, the stored relation on
        account.move.line. Depending on account_id alone (as this did) is why
        these totals could not be stored: nothing invalidated them when a bill
        was posted or a payment reconciled, so a stored value froze at 0.00.
        amount_residual is a stored field, so reconciliation propagates here
        even though it is written by the ORM rather than a public write().
        """
        for rec in self:
            # Every live state, so nothing goes missing mid-approval.
            all_bills = rec._get_project_bill_lines().mapped('move_id')
            rec.vendor_bill_count = len(all_bills)

            # Billed and paid amounts = posted bills only.
            posted_bills = rec._get_project_bill_lines(states=['posted']).mapped('move_id')
            rec.posted_bill_count = len(posted_bills)
            rec.billed_amount = sum(posted_bills.mapped('amount_total'))
            rec.payments_made = sum(
                b.amount_total - b.amount_residual for b in posted_bills
            )
            payments = posted_bills._get_reconciled_payments() if posted_bills else self.env['account.payment']
            rec.payment_count = len(payments)

    @api.depends('billed_amount', 'payments_made')
    def _compute_pending_payments(self):
        """What is billed but not yet paid, on posted bills."""
        for rec in self:
            rec.payments_pending = rec.billed_amount - rec.payments_made

    @api.depends('vendor_bill_count', 'posted_bill_count', 'payment_count')
    def _compute_billing_labels(self):
        """Stat-button captions. Left unstored so the wording resolves in the
        reader's language rather than whichever language last recomputed."""
        for rec in self:
            unposted = rec.vendor_bill_count - rec.posted_bill_count
            if unposted:
                rec.vendor_bill_label = _(
                    "%(total)s Vendor Bills · %(unposted)s unposted",
                    total=rec.vendor_bill_count, unposted=unposted)
            else:
                rec.vendor_bill_label = _("%s Vendor Bills", rec.vendor_bill_count)
            rec.payment_label = _("%s Payments Made", rec.payment_count)

    def action_view_vendor_bills(self):
        self.ensure_one()
        bills = self._get_project_bill_lines().mapped('move_id')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vendor Bills',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', bills.ids)],
            'context': {'default_move_type': 'in_invoice'},
        }

    def action_view_parent_project(self):
        """Open the project this one extends, from the Parent Project button."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Parent Project'),
            'res_model': 'project.project',
            'res_id': self.old_project_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_payments(self):
        self.ensure_one()
        posted_bills = self._get_project_bill_lines(states=['posted']).mapped('move_id')
        payments = posted_bills._get_reconciled_payments() if posted_bills else self.env['account.payment']
        return {
            'type': 'ir.actions.act_window',
            'name': 'Payments',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', payments.ids)],
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Constraints
    # ─────────────────────────────────────────────────────────────────────────

    def _check_pending_transactions_before_close(self):
        """Prevent closing the project when vendor bills or payments are pending."""
        for project in self:
            # ---------------------------------------------------------
            # Get Vendor Bills using the existing project bill logic
            # ---------------------------------------------------------
            bills = project._get_project_bill_lines().mapped('move_id')

            pending_bills = bills.filtered(
                lambda bill: bill.state not in ('posted', 'cancel')
            )
            # ---------------------------------------------------------
            # Get Payments using the existing project payment logic
            # ---------------------------------------------------------
            posted_bills = project._get_project_bill_lines(
                states=['posted']
            ).mapped('move_id')

            payments = (
                posted_bills._get_reconciled_payments()
                if posted_bills
                else self.env['account.payment']
            )

            # `in_process` is pending, so only paid/cancelled/rejected
            # payments are considered completed.
            pending_payments = payments.filtered(
                lambda payment: payment.state not in (
                    'paid',
                    'cancelled',
                    'rejected',
                )
            )

            # ---------------------------------------------------------
            # Block closing
            # ---------------------------------------------------------
            if pending_bills or pending_payments:
                message = _(
                    "Unable to Close the Project "
                    "because there are pending transactions."
                )

                if pending_bills:
                    message += _(
                        "\n\nPending Vendor Bills:\n%s"
                    ) % "\n".join(
                        "- %s" % bill.display_name
                        for bill in pending_bills
                    )

                if pending_payments:
                    message += _(
                        "\n\nPending Payments:\n%s"
                    ) % "\n".join(
                        "- %s [%s]" % (
                            payment.display_name,
                            dict(payment._fields['state'].selection)
                            .get(payment.state, payment.state),
                        )
                        for payment in pending_payments
                    )
                raise UserError(message)

    @api.constrains('geo_allocation_ids')
    def _check_geo_allocation_total(self):
        """The Beneficiary Location Breakdown must account for the whole
        project cost. Declared on the project (not on the line) so the check
        also fires when a row is deleted, which line constraints never see."""
        for rec in self:
            if not rec.geo_allocation_ids:
                continue
            total = sum(rec.geo_allocation_ids.mapped('percentage'))
            if float_compare(total, 100.0, precision_digits=2) != 0:
                raise ValidationError(_(
                    'The Beneficiary Location Breakdown must total exactly '
                    '100%% of the project cost (currently %(total).2f%% across '
                    '%(count)s location(s)).',
                    total=total, count=len(rec.geo_allocation_ids)))

    @api.constrains('budget_code_line_ids')
    def _check_budget_code_total(self):
        """When budget codes are split, the shares must cover the whole cost."""
        for rec in self:
            if not rec.budget_code_line_ids:
                continue
            total = sum(rec.budget_code_line_ids.mapped('percentage'))
            if float_compare(total, 100.0, precision_digits=2) != 0:
                raise ValidationError(_(
                    'The Budget Codes must total exactly 100%% of the project '
                    'cost (currently %(total).2f%% across %(count)s code(s)).',
                    total=total, count=len(rec.budget_code_line_ids)))

    @api.constrains('opening_date', 'closing_date')
    def _check_dates(self):
        for rec in self:
            if rec.opening_date and rec.closing_date:
                if rec.closing_date <= rec.opening_date:
                    raise ValidationError(_('Closing Date must be after Opening Date.'))
                
    @api.constrains('approval_date', 'opening_date')
    def _check_opening_after_approval_date(self):
        """A project cannot open before it was administratively approved."""
        for rec in self:
            if rec.approval_date and rec.opening_date \
                    and rec.opening_date < rec.approval_date:
                raise ValidationError(_(
                    "Opening Date (%(opening)s) is before the Approval Date "
                    "(%(approval)s).\n\nA project cannot start before it was "
                    "administratively approved."
                ) % {'opening': rec.opening_date, 'approval': rec.approval_date})

    @api.constrains('approval_fiscal_year_id', 'opening_date')
    def _check_opening_after_approval_year(self):
        """A project cannot start before the year it was approved in.

        Administrative approval comes first and registration follows, so an
        Opening Date earlier than the approval year means one of the two is
        wrong. Later years are left alone: a project approved late in one year
        routinely starts in the next, and a multi-year project runs well past
        its approval year."""
        for rec in self:
            fy = rec.approval_fiscal_year_id
            if rec.approval_date or not fy or not fy.date_from or not rec.opening_date:
                continue
            if rec.opening_date < fy.date_from:
                raise ValidationError(_(
                    "Opening Date (%(opening)s) is before Approval Year "
                    "%(year)s begins (%(start)s).\n\n"
                    "A project cannot start before the year it was "
                    "administratively approved in."
                ) % {
                    'opening': rec.opening_date,
                    'year': fy.display_name,
                    'start': fy.date_from,
                })

    @api.constrains(
    'type_of_project',
    'fiscal_year_id',
    'opening_date',
    'closing_date',
    )
    def _check_in_year_fiscal_year(self):
        for rec in self:
            if rec.type_of_project != 'in_year':
                continue
            if not rec.fiscal_year_id:
                continue
            fy = rec.fiscal_year_id
            if rec.opening_date and (
                rec.opening_date < fy.date_from
                or rec.opening_date > fy.date_to
            ):
                raise ValidationError(_(
                    "Opening Date must be within Fiscal Year %s.\n\n"
                    "Allowed period: %s to %s"
                ) % (
                    fy.display_name,
                    fy.date_from,
                    fy.date_to,
                ))
            if rec.closing_date and (
                rec.closing_date < fy.date_from
                or rec.closing_date > fy.date_to
            ):
                raise ValidationError(_(
                    "Closing Date must be within Fiscal Year %s.\n\n"
                    "Allowed period: %s to %s"
                ) % (
                    fy.display_name,
                    fy.date_from,
                    fy.date_to,
                ))  


    # ── NEW: block breakdown lines outside the project period ────────────────
    @api.constrains('year_breakdown_ids', 'opening_date', 'closing_date')
    def _check_year_breakdown_dates(self):
        for rec in self:
            if not rec.opening_date or not rec.closing_date:
                continue
            for line in rec.year_breakdown_ids:
                fy = line.fiscal_year_id
                if not fy:
                    continue
                if fy.date_from > rec.closing_date or fy.date_to < rec.opening_date:
                    raise ValidationError(_(
                        "Fiscal year '%s' is outside the project period (%s – %s)."
                    ) % (fy.name, rec.opening_date, rec.closing_date))

    @api.constrains('cost_estimate_total')
    def _check_cost_estimate_not_negative(self):
        for rec in self:
            if (rec.cost_estimate_total or 0.0) < 0:
                raise ValidationError(_("Total Cost Estimate cannot be negative."))

    @api.constrains('type_of_project', 'year_breakdown_ids')
    def _check_year_breakdown_required(self):
        for rec in self:
            if rec.type_of_project == 'multi_year' and not rec.year_breakdown_ids:
                raise ValidationError(_(
                    "A Multi-Year project requires at least one Year-wise "
                    "Breakdown line."
                ))

    # Parent Project / Project Category dependency - held back on Teshale's
    # instruction (19-OCT-2026 call). A continuing project rarely shares its
    # parent's category: a Maintenance project's parent is usually a New
    # project, so matching on category leaves the picker empty. The rule that
    # should replace it is still to be identified, so the logic is kept here
    # rather than deleted.
    # @api.constrains('old_project_id', 'project_category_id')
    # def _check_parent_category_matches(self):
    #     for rec in self:
    #         if not rec.old_project_id or not rec.project_category_id:
    #             continue
    #         if rec.old_project_id.project_category_id != rec.project_category_id:
    #             raise ValidationError(_(
    #                 'Parent Project "%(parent)s" is categorised as '
    #                 '%(parent_cat)s, but this project is %(own_cat)s. '
    #                 'A project can only continue another of the same '
    #                 'category.',
    #                 parent=rec.old_project_id.display_name,
    #                 parent_cat=(rec.old_project_id.project_category_id
    #                             .display_name or _('none')),
    #                 own_cat=rec.project_category_id.display_name))

    @api.constrains('old_project_id')
    def _check_parent_project(self):
        """A project may not be its own ancestor. The view domain excludes the
        record itself, but a longer A -> B -> A loop can only be caught here."""
        for rec in self:
            seen = rec
            parent = rec.old_project_id
            while parent:
                if parent in seen:
                    raise ValidationError(_(
                        "\"%s\" cannot be a parent of \"%s\" — that would "
                        "create a loop in the project hierarchy.",
                        rec.old_project_id.display_name, rec.display_name))
                seen |= parent
                parent = parent.old_project_id

    # @api.constrains('contract_id')
    # def _check_contract_eligibility(self):
    #     for record in self:
    #         if not record.contract_id:
    #             continue
    #
    #         contract = record.contract_id
    #
    #         if contract.state == 'cancel':
    #             raise ValidationError(
    #                 f"Contract '{contract.name}' is cancelled and cannot be linked."
    #             )
    #
    #         linked_project = self.env['project.project'].search([
    #             ('contract_id', '=', contract.id),
    #             ('id', '!=', record.id),
    #         ], limit=1)
    #         if linked_project:
    #             raise ValidationError(
    #                 f"Contract '{contract.name}' is already linked to "
    #                 f"project '{linked_project.name}'."
    #             )

    @api.constrains('contract_ids', 'department_id')
    def _check_contract_eligibility(self):
        for record in self:
            for contract in record.contract_ids:

                # 1. Must be in purchase state
                if contract.state != 'purchase':
                    raise ValidationError(
                        _("Contract '%s' is not active. "
                          "Only confirmed purchase orders can be linked.") % contract.name
                    )

                # 2. Contract segment1 must match project department
                if contract.segment1 != record.department_id:
                    raise ValidationError(
                        _("Contract '%(contract)s' segment '%(segment)s' "
                          "does not match project department '%(department)s'.",
                          contract=contract.name, segment=contract.segment1.name,
                          department=record.department_id.name)
                    )

                # 3. Must not be linked to another project
                linked_project = self.env['project.project'].search([
                    ('contract_ids', 'in', contract.id),
                    ('id', '!=', record.id),
                ], limit=1)
                if linked_project:
                    raise ValidationError(
                        _("Contract '%(contract)s' is already linked to "
                          "project '%(project)s'.",
                          contract=contract.name, project=linked_project.name)
                    )

    # ─────────────────────────────────────────────────────────────────────────
    # ORM
    # ─────────────────────────────────────────────────────────────────────────

    @api.onchange('province_id')
    def _onchange_province_id(self):
        self.district_id = False
        self.sub_district_id = False
        self.village_id = False
        self.x_plan5_id = self._get_geo_segment()

    @api.onchange('district_id')
    def _onchange_district_id(self):
        self.sub_district_id = False
        self.village_id = False
        self.x_plan5_id = self._get_geo_segment()

    @api.onchange('sub_district_id')
    def _onchange_sub_district_id(self):
        self.village_id = False
        self.x_plan5_id = self._get_geo_segment()

    @api.onchange('village_id')
    def _onchange_village_id(self):
        # Geo-Location segment = the deepest selected physical location level.
        self.x_plan5_id = self._get_geo_segment()

#     @api.onchange('asset_category_id')
#     def _onchange_asset_category_id(self):
#         self.asset_sub_category_id = False
#         self.asset_id = False
#
#     @api.onchange('asset_sub_category_id')
#     def _onchange_asset_sub_category_id(self):
#         self.asset_id = False

    # ── Auto-detect In-Year vs Multi-Year from the project dates ──
    @api.onchange('opening_date', 'closing_date')
    def _onchange_dates_set_type(self):
        for rec in self:
            if not rec.opening_date or not rec.closing_date:
                continue
            FY = rec.env['account.fiscal.year']
            fy_open = FY.search([
                ('date_from', '<=', rec.opening_date),
                ('date_to', '>=', rec.opening_date),
            ], limit=1)
            fy_close = FY.search([
                ('date_from', '<=', rec.closing_date),
                ('date_to', '>=', rec.closing_date),
            ], limit=1)
            if fy_open and fy_close:
                # Same fiscal year → In-Year; different fiscal years → Multi-Year
                rec.type_of_project = (
                    'in_year' if fy_open.id == fy_close.id else 'multi_year'
                )
            else:
                # No fiscal year records for these dates → fall back to calendar year
                rec.type_of_project = (
                    'in_year'
                    if rec.opening_date.year == rec.closing_date.year
                    else 'multi_year'
                )

    # ── NEW: suggest first_year_amount from the opening-year breakdown line ──
    @api.onchange('year_breakdown_ids', 'opening_date')
    def _onchange_year_breakdown_first_amount(self):
        if not self.opening_date or not self.year_breakdown_ids:
            return
        for line in self.year_breakdown_ids:
            fy = line.fiscal_year_id
            if fy and fy.date_from <= self.opening_date <= fy.date_to:
                self.first_year_amount = line.amount
                return

    @api.onchange('is_contract_enabled')
    def _onchange_is_contract_enabled(self):
        if not self.is_contract_enabled:
            self.contract_ids = [(5, 0, 0)]  # clear all
            self.project_title = False
            self.type_of_project = False
            self.program_id = False
            # self.department_id = False
            self.implementing_agency_id = False
            self.funding_agency_id = False
            self.opening_date = False
            self.closing_date = False
            self.from_contract = False
            self.contract_ref = False

    @api.onchange('contract_ids')
    def _onchange_contract_ids_autopopulate(self):
        """Auto-populate the project from the linked Contract (contract-driven
        project only). Fires just when a contract is linked - via the Contract's
        "Create Project" button or when the user enables Contract and picks one -
        so the normal (non-contract) project creation flow is untouched.

        Segment combinations are intentionally NOT pulled from the contract: the
        contract's product lines carry no project segment; the project segment is
        written back to the contract on approval instead. Total Cost Estimate is
        auto-filled from the contract's product-lines total."""
        contract = self.contract_ids[:1]
        if not contract:
            # All contracts unlinked: drop the milestones copied from them.
            self._sync_contract_milestones()
            return
        # Enable Contract + link the origin contract.
        self.is_contract_enabled = True
        self.from_contract = True
        self.contract_ref = contract.name
        # Fill only-when-empty so the normal manual process is respected: the
        # user sets the Organization first, then picks the contract - we never
        # overwrite what they already entered.
        if not self.department_id and contract.segment1:
            self.department_id = contract.segment1
        if not self.project_title and contract.procurement_title:
            self.project_title = contract.procurement_title
        if not self.type_of_project and contract.project_type:
            self.type_of_project = contract.project_type
        if not self.opening_date and contract.date_order:
            self.opening_date = contract.date_order.date()
        if not self.closing_date and contract.date_planned:
            self.closing_date = contract.date_planned.date()
        # Total Cost Estimate = contract product-lines total (contract-driven).
        self.cost_estimate_total = sum(self.contract_ids.mapped('amount_total'))
        # Deliverables / milestones follow the linked contracts.
        self._sync_contract_milestones()

    def _sync_contract_milestones(self):
        """Keep the project milestones in step with the linked contracts.

        - Each linked contract's payment milestones are added once (name,
          deadline, deliverable = the milestone's products, amount).
        - A milestone already present - copied earlier, or passed by the
          contract's Create Project button - is not added again (matched by
          source milestone, else by name + amount).
        - Milestones copied from a contract that is no longer linked are
          removed. Milestones entered by hand are never touched."""
        contracts = self.contract_ids
        keep = self.milestone_ids.filtered(
            lambda m: not m.source_contract_id
            or m.source_contract_id._origin in contracts._origin)
        existing_refs = set(keep.mapped('source_milestone_ref'))
        existing_keys = {(m.name, round(m.payment_amount or 0.0, 2))
                         for m in keep}
        Milestone = self.env['project.milestone']
        added = Milestone
        for vals in self._contract_milestone_vals(contracts):
            key = (vals['name'], round(vals['payment_amount'] or 0.0, 2))
            if vals['source_milestone_ref'] in existing_refs or key in existing_keys:
                continue
            existing_keys.add(key)
            added |= Milestone.new(vals)
        if added or keep != self.milestone_ids:
            self.milestone_ids = keep | added

    @api.model
    def _contract_milestone_vals(self, contracts):
        """Project milestone values from the contracts' payment milestones,
        the same mapping as the contract's Create Project button."""
        vals = []
        for contract in contracts:
            contract = contract._origin or contract
            if 'payment_milestone_ids' not in contract._fields:
                continue
            for milestone in contract.payment_milestone_ids:
                vals.append({
                    'name': milestone.name,
                    'deadline': milestone.schedule_date,
                    'deliverable': ', '.join(
                        milestone.product_ids.mapped('display_name')),
                    'payment_amount': milestone.amount,
                    'source_contract_id': contract.id,
                    'source_milestone_ref': milestone.id,
                })
        return vals

    def _clear_contract_fields_except_department(self):
        """Reset contract-driven fields but preserve department_id."""
        self.project_title = False
        self.type_of_project = False
        self.program_id = False
        self.implementing_agency_id = False
        self.funding_agency_id = False
        self.opening_date = False
        self.closing_date = False
        self.from_contract = False
        self.contract_ref = False

    def _clear_contract_fields(self):
        """Reset all contract-driven fields."""
        self.project_title = False
        self.type_of_project = False
        self.program_id = False
        # self.department_id = False
        self.implementing_agency_id = False
        self.funding_agency_id = False
        self.opening_date = False
        self.closing_date = False
        self.from_contract = False
        self.contract_ref = False

    @api.depends('department_id', 'department_id.ordinator_id')
    def _compute_ordinator_id(self):
        """Ordonator comes from the selected Organization's analytic account
        (which itself inherits from its parent organization), not the logged-in
        user. Stays editable (store=True, readonly=False)."""
        for rec in self:
            if rec.department_id:
                rec.ordinator_id = rec.department_id.ordinator_id
            elif not rec.ordinator_id:
                rec.ordinator_id = False

    @api.onchange('department_id')
    def _onchange_department_id(self):
        """Clear contracts when department changes."""
        if not self._origin.id and self.env.context.get('default_contract_ids'):
            # New record, contract explicitly pre-set by caller — don't clear it.
            pass
        else:
            self.contract_ids = [(5, 0, 0)]
            self._clear_contract_fields_except_department()
        # Analytic tab Organization mirrors the top Organization.
        if 'x_plan2_id' in self._fields:
            self.x_plan2_id = self.department_id

    @api.onchange('program_id', 'is_part_of_program')
    def _onchange_program_analytic(self):
        # Analytic tab Program mirrors the selected Program.
        if 'x_plan4_id' in self._fields:
            self.x_plan4_id = self.program_id if self.is_part_of_program else False

    @api.onchange('funding_source_type', 'funding_agency_id')
    def _onchange_funding_analytic(self):
        # Analytic tab Source of Fund: single -> the funding agency; multiple ->
        # left blank (handled separately via the funding ratio split).
        if 'x_plan6_id' in self._fields:
            self.x_plan6_id = (
                self.funding_agency_id
                if self.funding_source_type == 'single' else False
            )

    @api.depends('department_id', 'x_plan4_id', 'x_plan5_id', 'x_plan6_id', 'account_id')
    def _compute_procurement_plan_domain(self):
        for record in self:
            domain = []

            # 1. segment1 on procurement.plan must match department_id
            if record.department_id:
                domain.append(('segment1', '=', record.department_id.id))
            else:
                record.procurement_plan_domain = [('id', '=', False)]
                continue

            # 2. Filter via procurement.plan.line matching segments
            line_domain = []
            if record.x_plan4_id:
                line_domain.append(('segment3', '=', record.x_plan4_id.id))
            if record.x_plan5_id:
                line_domain.append(('segment4', '=', record.x_plan5_id.id))
            if record.x_plan6_id:
                line_domain.append(('segment5', '=', record.x_plan6_id.id))
            if record.account_id:
                line_domain.append(('segment6', '=', record.account_id.id))

            if line_domain:
                matching_lines = self.env['procurement.plan.line'].search(line_domain)
                matching_plan_ids = matching_lines.mapped('plan_id').ids
                domain.append(('id', 'in', matching_plan_ids))

            record.procurement_plan_domain = domain

    def _populate_from_contract(self, po, company):
        """Populate project fields from the given purchase order."""

        # ── Basic contract info ────────────────────────────────────────────────
        self.project_title = po.procurement_title or po.name
        if po.project_type:
            self.type_of_project = po.project_type
        self.from_contract = True
        self.contract_ref = po.name

        # ── Dates ──────────────────────────────────────────────────────────────
        if po.date_order:
            self.opening_date = po.date_order.date()
        if po.date_planned:
            self.closing_date = po.date_planned.date()

        # ── Analytic segments → project fields (plan-aware) ───────────────────
        org_plan = company.project_org_plan_id
        prog_plan = company.project_programme_plan_id
        fund_plan = company.project_funding_plan_id

        dept_set = imp_set = prog_set = fund_set = False

        for i in range(1, 11):
            seg = getattr(po, f'segment{i}', False)
            if not seg:
                continue
            if org_plan and seg.plan_id == org_plan:
                if not dept_set:
                    self.department_id = seg
                    dept_set = True
                if not imp_set:
                    self.implementing_agency_id = seg
                    imp_set = True
            elif prog_plan and seg.plan_id == prog_plan:
                if not prog_set:
                    self.program_id = seg
                    prog_set = True
            elif fund_plan and seg.plan_id == fund_plan:
                if not fund_set:
                    self.funding_agency_id = seg
                    fund_set = True

        # ── Fallback to positional segments when no plan is configured ────────
        if not dept_set and po.segment1:
            self.department_id = po.segment1
            if not imp_set:
                self.implementing_agency_id = po.segment1
        if not prog_set and po.segment3:
            self.program_id = po.segment3

    @api.onchange('contract_ids')
    def _onchange_contract_ids(self):
        # Block selection if department is not set
        if self.contract_ids and not self.department_id:
            self.contract_ids = [(5, 0, 0)]
            return {
                'warning': {
                    'title': _('Department Required'),
                    'message': _('Please select a Department before choosing contracts.'),
                }
            }

        if not self.contract_ids:
            self._clear_contract_fields()
            return

        # Only populate project fields from the first (primary) contract.
        # If fields are already filled (project_title set), additional contracts
        # are linked for tracking only — no overwrite.
        if not self.project_title:
            po = self.contract_ids[0]
            company = self.env.company
            self._populate_from_contract(po, company)

    @api.model
    def _default_sub_status(self):
        model = self.env['ir.model']._get(self._name)

        return self.env['sub.status'].search([
            ('status_type', '=', 'new'),
            ('model_ids', '=', model.id),
        ], limit=1)

    def copy(self, default=None):
        # Prevent document slots from being copied. The mixin's create() hook
        # will populate fresh slots for the duplicated project automatically.
        default = dict(default or {})
        default['document_record_ids'] = False
        if 'geo_allocation_ids' in default:
            # The caller (Revision engine) copies the breakdown rows itself:
            # building the single-location row here too would duplicate it.
            self = self.with_context(skip_single_geo_allocation=True)
        return super().copy(default)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        # Build the Budget Combinations rows for records created without them
        # (e.g. created programmatically or from a form that had no onchange).
        records.filtered(
            lambda r: not r.budget_combination_ids
        ).with_context(_skip_combo_rebuild=True)._rebuild_budget_combinations()
        if not self.env.context.get('skip_single_geo_allocation'):
            records._apply_single_geo_allocation()
            records._apply_budget_location_flag()
        return records

    # Fields whose change should prompt linked draft procurement plan lines
    # to be refreshed (segments / amount pulled into the plan).
    _PLAN_SYNC_FIELDS = {
        'x_plan4_id', 'x_plan5_id', 'x_plan6_id', 'budget_code_id',
        'cost_estimate_total', 'financial_approval_inyear', 'type_of_project',
        'account_id',
    }

    def _flag_procurement_lines_updated(self):
        """Flag DRAFT procurement plan lines linked to these projects so the
        officer is prompted to refresh (segments/amount changed here)."""
        if 'procurement.plan.line' not in self.env:
            return
        Line = self.env['procurement.plan.line']
        for project in self:
            if project.account_id:
                domain = ['|',
                          ('adhoc_project_id', '=', project.id),
                          ('segment6', '=', project.account_id.id)]
            else:
                domain = [('adhoc_project_id', '=', project.id)]
            lines = Line.search(domain).filtered(
                lambda l: l.plan_id.state == 'draft' and not l.is_updated
            )
            if lines:
                lines.write({'is_updated': True})

    # Fields the Single Location breakdown row is derived from; a change to
    # any of them re-applies the collapse on save.
    _GEO_SINGLE_SYNC_FIELDS = {
        'geo_location_type', 'province_id', 'district_id', 'sub_district_id',
        'village_id', 'cost_estimate_total', 'geo_allocation_ids',
    }

    def write(self, vals):
        res = super().write(vals)
        if self._PLAN_SYNC_FIELDS & set(vals.keys()):
            self._flag_procurement_lines_updated()
        if self._GEO_SINGLE_SYNC_FIELDS & set(vals.keys()):
            self._apply_single_geo_allocation()
            self._apply_budget_location_flag()
        return res

    def _create_analytic_account(self):
        """Create the project analytic account under the configured Project plan."""
        plan = self.env.company.project_analytic_plan_id
        if not plan:
            return super()._create_analytic_account()
        analytic = self.env['account.analytic.account'].create({
            'name': self.name,
            'plan_id': plan.id,
            'company_id': self.company_id.id if self.company_id else False,
        })
        self.account_id = analytic

    # ── Code Generation Logic ─────────────────────────────────────────────────

    def _generate_project_code(self):
        """
        Build the project code from the 4 classification codes + a 3-digit sequence.
        Format (approved):  CATNATTOFYSEQ  — 9 chars, no separators
          CAT – 1 char  (project_category_id.code)
          NAT – 1 char  (project_nature_id.code)
          TO  – 2 chars (project_type_output_id.code)
          YR  – 2 digits: the APPROVAL year (approval_fiscal_year_id) for an
                approved project, since the segment must carry the year the
                project was administratively approved rather than the fiscal
                year it was registered in. The pending_approval request ID
                still uses fiscal_year_id - nothing has been approved yet, so
                there is no approval year to read.
          SEQ – 3 digits (ir.sequence project.config.sequence)
        For pending_approval the request ID uses the project.request sequence.
        """
        self.ensure_one()

        missing = []
        if not self.project_category_id:
            missing.append('Category')
        if not self.project_nature_id:
            missing.append('Nature')
        if not self.project_type_output_id:
            missing.append('Type of Project')
        if not self.fiscal_year_id:
            missing.append('Fiscal Year')
        if self.state == 'approved' and not (
                self.approval_date or self.approval_fiscal_year_id):
            missing.append('Approval Date')
        if missing:
            raise UserError(
                _('The following fields are required to generate the Project Code:\n- %s')
                % '\n- '.join(missing)
            )

        cat_code = self.project_category_id.code.upper()
        nat_code = self.project_nature_id.code.upper()
        to_code  = self.project_type_output_id.code.upper()
        fiscal_year = str(self.fiscal_year_id.name)
        fy_code = fiscal_year[-2:]

        if self.state == "pending_approval":
            sequence = self.env['ir.sequence'].next_by_code('project.request') or '00000'
            return f"{sequence}{cat_code}{nat_code}{to_code}{fy_code}"

        if self.state == "approved":
            Seq = self.env['ir.sequence']
            AAA = self.env['account.analytic.account'].sudo()
            # The approved code - which becomes the analytic account's code,
            # i.e. the project segment - carries the approval year.
            approval_code = (str(self.approval_date.year)[-2:]
                             if self.approval_date
                             else str(self.approval_fiscal_year_id.name)[-2:])
            base = f"{cat_code}{nat_code}{to_code}{approval_code}"
            # The trailing sequence only guarantees a unique Reference if its
            # counter is ahead of every code already in use. After a DB
            # restore/import the counter can lag and hand back a number that is
            # already taken (-> "Reference should be unique!"). Draw the next
            # sequence number until the resulting code is actually free.
            code = f"{base}{Seq.next_by_code('project.config.sequence') or '000'}"
            guard = 0
            while AAA.search_count([('code', '=', code)]) and guard < 10000:
                guard += 1
                code = f"{base}{Seq.next_by_code('project.config.sequence') or '000'}"
            return code

    # def action_request_validation(self):
    #     """
    #     Called when the 'Request Validation' button is clicked and
    #     action to setting the state to approves is called.
    #     - Generates the project code (if not already set).
    #     - Moves the approval state from draft → pending_approval.
    #     """
    #     for record in self:
    #         if not record.project_code and record.state == "approved":
    #             code = record._generate_project_code()
    #             record.project_code = code
    #         elif record.request_id == 'New' and record.state == 'pending_approval':
    #             code = record._generate_project_code()
    #             record.request_id = code
    #         elif record.state == 'draft' and record.is_restarted:
    #             record.project_code = ''
    #     return True

    def action_request_validation(self, sub_status_type):
        """
        Called when the 'Request Validation' button is clicked and
        action to setting the state to approves is called.
        - Generates the project code (if not already set).
        - Moves the approval state from draft → pending_approval.
        """
        for record in self:
            if not record.project_code and record.state == "approved":
                # Generate once — never overwrite an existing code
                record.project_code = record._generate_project_code()
            elif record.request_id == 'New' and record.state == 'pending_approval':
                record.request_id = record._generate_project_code()
            # project_code is never cleared on restart — sequence is consumed once only
        return True

    def _synced_analytic_fields(self):
        """Return mapping of x_planN_id field name → value from the business field."""
        company = self.env.company
        mapping = {}
        for plan_field, value in [
            (company.project_org_plan_id, self.department_id),
            (company.project_programme_plan_id, self.program_id),
            (company.project_funding_plan_id, self.funding_agency_id),
        ]:
            if plan_field:
                mapping[plan_field._column_name()] = value
        return mapping

    @api.onchange('department_id', 'program_id', 'funding_agency_id')
    def _onchange_sync_analytic_segments(self):
        for fname, value in self._synced_analytic_fields().items():
            if fname in self._fields:
                setattr(self, fname, value)

    def write(self, vals):
        result = super().write(vals)
        sync_triggers = {'department_id', 'program_id', 'funding_agency_id'}
        if sync_triggers & set(vals):
            for rec in self:
                for fname, value in rec._synced_analytic_fields().items():
                    if fname in rec._fields:
                        super(type(self), rec).write({fname: value.id or False})

        if 'project_category_id' in vals:
            for rec in self:
                cat_type = rec.project_category_id.type if rec.project_category_id else False
                if cat_type == 'new' and (rec.old_project_id or rec.is_parent):
                    super(type(self), rec).write(
                        {'old_project_id': False, 'is_parent': False})

        if vals.get('is_parent') is False:
            for rec in self:
                if rec.old_project_id:
                    super(type(self), rec).write({'old_project_id': False})

        # Write-back: when approved, stamp segment6 on all linked POs
        if vals.get('state') == 'approved':
            for rec in self:
                if rec.account_id and rec.contract_ids:
                    rec.contract_ids.sudo().write({'segment6': rec.account_id.id})

        # Also stamp when contracts are added to an already-approved project
        if 'contract_ids' in vals:
            for rec in self.filtered(lambda r: r.state == 'approved' and r.account_id):
                rec.contract_ids.sudo().write({'segment6': rec.account_id.id})

        # (Removed) Ad-hoc segment6 write-back to the originating plan line - the
        # plan now selects an already-approved project directly.

        # Rebuild the Budget Combinations when the combination/funding changed.
        # Guarded so a Fetch-Balance save (only approved_amount changes) does not
        # wipe the rows, and to avoid recursion from the rebuild's own write.
        if (set(self._COMBO_TRIGGER_FIELDS) & set(vals)
                and not self.env.context.get('_skip_combo_rebuild')):
            self.with_context(_skip_combo_rebuild=True)._rebuild_budget_combinations()

        return result

    def _get_view(self, view_id=None, view_type='form', **options):
        """Inject the read-only Budget Combinations table into the Analytic tab,
        directly below the analytic segment fields.

        The Analytic tab is not defined in any code view (it is merged from a
        DB/Studio-level inheritance), so it cannot be targeted by a static XML
        xpath. Here we work on the fully combined arch, anchor on the analytic
        (x_plan) fields and append the table to that page. If the tab/fields are
        not present the injection is skipped, so the form never breaks."""
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type != 'form':
            return arch, view
        if arch.xpath("//field[@name='budget_combination_ids']"):
            return arch, view  # already present, don't duplicate
        # Anchor: the page that contains the analytic segment (x_plan) fields.
        page = None
        for fld in arch.xpath("//field[starts-with(@name,'x_plan')]"):
            ancestors = fld.xpath("ancestor::page[1]")
            if ancestors:
                page = ancestors[0]
                break
        if page is None:
            pages = arch.xpath("//page[@string='Analytic']")
            page = pages[0] if pages else None
        if page is None:
            return arch, view  # Analytic tab not present -> skip safely

        # Hide the individual analytic segment fields (Project / Organization /
        # Program / Geo-Location / Source of Fund) - the Budget Combinations
        # table below is what is used from now on.
        for seg in page.xpath(".//field"):
            nm = seg.get('name')
            if nm == 'account_id' or (
                    nm and nm.startswith('x_plan') and nm.endswith('_id')):
                seg.set('invisible', '1')

        # Fetch Balance button at the top of the table.
        etree.SubElement(page, 'button', {
            'name': 'action_fetch_budget', 'type': 'object',
            'string': 'Fetch Balance', 'class': 'btn-primary', 'icon': 'fa-refresh', 'invisible': 'not budget_approved'})

        field = etree.SubElement(page, 'field', {
            'name': 'budget_combination_ids', 'nolabel': '1', 'readonly': '1'})
        lst = etree.SubElement(field, 'list', {
            'create': 'false', 'edit': 'false', 'delete': 'false'})

        def _col(name, string=None, **attrs):
            spec = {'name': name}
            if string:
                spec['string'] = string
            spec.update(attrs)
            etree.SubElement(lst, 'field', spec)

        _col('currency_id', column_invisible='1')
        _col('fiscal_year_id', 'Fiscal Year')
        _col('account_id', 'Project')
        _col('department_id', 'Organization')
        _col('program_id', 'Program')
        _col('geo_segment_id', 'Geo-Location')
        _col('budget_code_id', 'Budget Code')
        _col('funding_agency_id', 'Source of Fund')
        _col('percentage', '%')
        _col('amount', sum='Total', widget="monetary")
        _col('approved_amount', 'Available Budget', sum='Total', widget="monetary")
        return arch, view

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            arch = etree.fromstring(arch_str.encode('utf-8') if isinstance(arch_str, str) else arch_str)
        except Exception:
            return res

        company = self.env.company
        company_allowed_plan_ids = set(company.allowed_analytic_plan_ids.ids)

        for node in arch.xpath("//field"):
            field_name = node.get('name')
            if not field_name or not field_name.startswith('x_plan') or not field_name.endswith('_id'):
                continue
            try:
                plan_id = int(field_name[6:-3])
            except ValueError:
                continue
            if plan_id not in company_allowed_plan_ids:
                node.set('invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))

        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res


# class AccountAssetGroupDisplay(models.Model):
#     _inherit = 'account.asset.group'
#
#     def _compute_display_name(self):
#         for rec in self:
#             names = []
#             current = rec
#             while current:
#                 names.append(current.name)
#                 current = current.parent_id
#             rec.display_name = ' / '.join(reversed(names))
