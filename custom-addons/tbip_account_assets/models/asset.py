# -*- encoding: utf-8 -*-
##############################################################################
#
# ERP Heritage
# Copyright (C) 2026 (https://www.erpheritage.com.au/)
#
##############################################################################
"""
Fixed asset record.

State machine:

  draft -> running -> paused -> running -> ...
                              \\-> fully_depreciated
                              \\-> disposed

draft: schedule not yet generated and approved.
running: schedule exists, monthly cron auto posts due lines.
paused: schedule exists, cron skips this asset.
fully_depreciated: net book value reached salvage; cron skips.
disposed: terminated by disposal wizard; cron skips.
"""

import calendar
import json
import logging
from datetime import date

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class Asset(models.Model):
    _name = 'asset.asset'
    _description = "Fixed Asset"
    _inherit = [
        'mail.thread', 'mail.activity.mixin', 'cron.batch.mixin',
        'workflow.guard',
    ]
    _order = 'code desc, in_service_date desc, id desc'

    # Lifecycle state may only change through this model's own actions
    # (action_activate / action_capitalise / action_pause / action_resume /
    # action_set_to_draft / _maybe_mark_fully_depreciated) and the disposal
    # wizard, never a direct RPC write that would skip the posting checks.
    _eh_guarded_fields = ('state',)

    name = fields.Char(
        required=True, copy=False, default='/', tracking=True,
    )
    code = fields.Char(
        copy=False, tracking=True,
        help="Internal asset tag, e.g. ITHW-2026-0001.",
    )
    serial_number = fields.Char(
        copy=False, tracking=True,
        help="Serial number captured at acquisition (carried from the "
             "acquisition request).",
    )
    post_journals = fields.Boolean(
        string="Post Journal Entries",
        default=False,
        tracking=True,
        help="Defaulted from the category. When off (cash-basis), "
             "schedules are memorandum-only, no journals are posted, and "
             "posting-account setup is not required to activate.",
    )
    category_id = fields.Many2one(
        'asset.category', string="Category", required=True,
        ondelete='restrict', tracking=True,
    )
    classification_id = fields.Many2one(
        'asset.classification',
        related='category_id.classification_id',
        string="Classification", store=True, readonly=True,
    )
    product_id = fields.Many2one(
        'product.product', string="Product", copy=False,
        ondelete='set null',
        help="The product this asset corresponds to. Populated at "
             "registration from the acquisition request; used by "
             "downstream processes such as monetisation.",
    )
    segment1 = fields.Many2one(
        'account.analytic.account', string="Organisation", tracking=True,
        required=True,
        help="Segment 1 (Organisation), carried from the acquisition "
             "request.",
    )
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one(
        'account.analytic.account', string='Segment 10')
    # Location (administrative geo hierarchy), carried from the request
    geo_plan_id = fields.Many2one(
        'account.analytic.plan', compute='_compute_geo_plan',
        string='Geo Plan',
    )
    province_id = fields.Many2one(
        'account.analytic.account', string='Province')
    district_id = fields.Many2one(
        'account.analytic.account', string='District')
    sub_district_id = fields.Many2one(
        'account.analytic.account', string='Sub-district')
    village_id = fields.Many2one(
        'account.analytic.account', string='Village')

    def _compute_geo_plan(self):
        company = self.env.company
        plan = getattr(company, 'project_geo_plan_id', False)
        for rec in self:
            rec.geo_plan_id = plan

    deferred_type = fields.Selection(
        [
            ('asset', "Fixed asset (depreciation)"),
            ('deferred_revenue', "Deferred revenue (recognition over time)"),
            ('deferred_expense', "Deferred expense (recognition over time)"),
        ],
        default='asset', required=True, tracking=True,
        help=(
            "Depreciation engine flavour. 'asset' is a regular fixed "
            "asset whose net book value declines as accumulated "
            "depreciation rises. 'deferred_revenue' recognises a "
            "pre-paid revenue balance into income over the schedule. "
            "'deferred_expense' recognises a pre-paid expense into the "
            "P&L over the schedule. The same schedule generator and "
            "lifecycle apply; only the journal entry posted on each "
            "line differs."
        ),
    )
    state = fields.Selection([
        ('draft', "Draft"),
        ('pending_approval', "Pending Approval"),
        ('approved', "Approved"),
        ('running', "Running"),
        ('paused', "Paused"),
        ('fully_depreciated', "Fully Depreciated"),
        ('disposed', "Disposed"),
    ], default='draft', required=True, tracking=True)

    # ---- acquisition ----
    partner_id = fields.Many2one('res.partner', string="Vendor", tracking=True)
    invoice_id = fields.Many2one(
        'account.move', string="Origin Bill",
        domain="[('move_type', '=', 'in_invoice')]",
    )
    acquisition_date = fields.Date(
        required=True, default=fields.Date.context_today, tracking=True,
    )
    in_service_date = fields.Date(
        required=True, default=fields.Date.context_today, tracking=True,
        help="Date the asset entered service. Drives the schedule start.",
    )
    acquisition_cost = fields.Monetary(required=True, tracking=True)
    salvage_value = fields.Monetary(default=0.0, tracking=True)

    detail_type = fields.Selection(
        related='category_id.detail_type',
        string="Detail Profile", store=True, readonly=True,
    )

    # building assets
    building_description = fields.Text(string="Building Description")
    building_address = fields.Text(string="Full Address")
    building_size = fields.Float(string="Size (m2)", digits=(16, 2))
    building_number_of_floors = fields.Integer(string="Number of Floors")

    # ---- Equipment ----
    equipment_description = fields.Text(string="Equipment Description")
    equipment_make = fields.Char(string="Equipment Make")
    equipment_model = fields.Char(string="Equipment Model")

    # ---- Vehicles ----
    vehicle_category = fields.Selection([
        ('car', "Car"),
        ('bus', "Bus"),
        ('truck', "Truck"),
    ], string="Vehicle Category")
    vehicle_make = fields.Char(string="Vehicle Make")
    vehicle_model = fields.Char(string="Vehicle Model")
    vehicle_plate_number = fields.Char(string="Plate Number")

    # ---- Computers / Laptops ----
    computer_description = fields.Text(string="Computers Description")
    computer_make = fields.Char(string="Computers Make")
    computer_model = fields.Char(string="Computers Model")
    computer_ownership_details = fields.Char(string="Ownership Details")

    # ---- Land ----
    land_value = fields.Monetary(string="Value", currency_field='currency_id')
    land_address = fields.Text(string="Land Full Address")
    land_use_description = fields.Text(string="Use Description")

    # ---- Heritage Assets ----
    heritage_description = fields.Text(string="Heritage Description")
    heritage_location = fields.Char(string="Heritage Location")
    heritage_condition = fields.Selection([
        ('excellent', "Excellent"),
        ('good', "Good"),
        ('fair', "Fair"),
        ('poor', "Poor"),
    ], string="Condition")
    heritage_custodian_department = fields.Char(string="Custodian Department")
    heritage_legal_basis = fields.Text(string="Legal Basis")

    # ---- Software Licenses ----
    software_license_name = fields.Char(string="License Name")
    software_license_vendor = fields.Many2one(
        'res.partner', string="License Vendor", domain=[('supplier_rank', '>', 0)])
    software_license_version = fields.Char(string="Version")
    software_license_seats = fields.Integer(string="Number of Seats")
    software_license_key_reference = fields.Char(
        string="License Key Reference",
        help="Reference to the key held in the secure key register. "
             "Do not record the key itself here.")
    software_license_expiry_date = fields.Date(string="Expiry Date")
    software_license_acquisition_cost = fields.Monetary(
        string="License Acquisition Cost", currency_field='currency_id')

    # ---- Spectrum & Frequency Rights ----
    spectrum_band = fields.Char(string="Spectrum Band")
    spectrum_frequency_range = fields.Char(string="Frequency Range")
    spectrum_license_number = fields.Char(string="License Number")
    spectrum_issuing_authority = fields.Char(string="Issuing Authority")
    spectrum_license_period = fields.Char(string="License Period")
    spectrum_assigned_cost = fields.Monetary(
        string="Assigned Cost", currency_field='currency_id')

    # ---- depreciation parameters ----
    method = fields.Selection([
        ('straight_line', "Straight Line"),
        ('reducing_balance', "Reducing Balance"),
        ('units_of_production', "Units of Production (Preview)"),
        ('prime_cost', "Prime Cost (AU tax)"),
        ('diminishing_value', "Diminishing Value (AU tax)"),
        ('manual', "Manual"),
    ], required=True, default='straight_line', tracking=True,
        help=(
            "Primary depreciation method posted to the GL. Straight "
            "Line and Reducing Balance are the standard accounting "
            "methods. Prime Cost and Diminishing Value are AU tax-"
            "compliant variants (factor 2.0 by default for DV per the "
            "post-2006 AU tax ruling). Use additional books for "
            "parallel methods (statutory + tax + IFRS)."
        ),
    )

    is_instant_write_off = fields.Boolean(
        string="Instant write-off",
        default=False,
        tracking=True,
        help=(
            "When set, the schedule writes off the entire depreciable "
            "amount in the first period regardless of useful life. "
            "Used by the AU instant-asset-write-off (currently AUD "
            "20,000 threshold for small business; check ATO for the "
            "current cap and end date) and similar fast-deduction "
            "regimes. Salvage value is honoured."
        ),
    )

    # ---- asset under construction ----
    is_under_construction = fields.Boolean(
        string="Under construction",
        default=False, tracking=True,
        help=(
            "When set, the asset is treated as work in progress. No "
            "depreciation schedule is generated and no JE posts. "
            "Acquisition cost accumulates on the configured AUC "
            "account until action_capitalise transfers the balance "
            "to the asset account, sets the in-service date, and "
            "starts depreciation. Use for projects that capitalise "
            "over multiple periods (e.g. a building under "
            "construction, software in development)."
        ),
    )
    auc_account_id = fields.Many2one(
        'account.account',
        string="AUC Holding Account",
        help=(
            "Balance-sheet account that carries the asset's cost "
            "while it is under construction. On capitalisation, the "
            "JE debits asset_account_id and credits this account."
        ),
    )
    capitalised_at = fields.Datetime(
        readonly=True, copy=False, tracking=True,
        help="Timestamp when the AUC was capitalised.",
    )
    capitalised_by_id = fields.Many2one(
        'res.users', readonly=True, copy=False,
    )
    useful_life_months = fields.Integer(
        string="Useful Life (months)", tracking=True,
        default=lambda self: (
            self.env.company.eh_asset_default_useful_life_months or 60
        ),
    )
    declining_factor = fields.Float(default=2.0, tracking=True)
    prorate_first_period = fields.Boolean(default=True, tracking=True)
    prorata_mode = fields.Selection(
        [
            ('none', "Full first period"),
            ('daily', "By days in service"),
            ('half', "Half first period (mid-period convention)"),
        ],
        tracking=True,
        help="Overrides the day-based first-period proration when set. "
             "'none' charges a full first period; 'half' charges half (the "
             "mid-period / half-year convention used by some tax regimes); "
             "'daily' prorates by days in service. When blank, the Prorate "
             "First Period switch applies.",
    )

    # units of production parameters
    total_units = fields.Float(
        help="Total units expected over the asset life "
             "(units of production method).",
    )
    units_used = fields.Float(
        help="Cumulative units consumed. Drives next depreciation under "
             "units of production method.",
    )

    # ---- IAS 38 intangible assets ----
    asset_class = fields.Selection(
        [
            ('tangible', "Tangible (IAS 16)"),
            ('intangible', "Intangible (IAS 38)"),
        ],
        default='tangible', required=True, tracking=True,
        help=(
            "Measurement standard the asset falls under. Tangible "
            "assets (property, plant and equipment) follow IAS 16; "
            "intangible assets (software, licences, brands, goodwill, "
            "capitalised development) follow IAS 38, which adds the "
            "indefinite-life regime (no amortisation, mandatory annual "
            "impairment testing) and the development-cost "
            "capitalisation gate (IAS 38.57)."
        ),
    )
    is_indefinite_life = fields.Boolean(
        string="Indefinite useful life",
        default=False, tracking=True,
        help=(
            "IAS 38.107-108: an intangible asset with an indefinite "
            "useful life is NOT amortised. Instead IAS 36.10 requires "
            "an impairment test annually, and whenever there is an "
            "indication of impairment. Setting this flag blocks "
            "schedule generation and amortisation posting, and places "
            "the asset in the annual impairment-test population "
            "enforced by the IAS 36 annual-test cron."
        ),
    )
    dev_cost_capitalisation = fields.Boolean(
        string="Capitalised development cost",
        default=False, tracking=True,
        help=(
            "Marks an intangible asset arising from development. IAS "
            "38.57 permits capitalisation only when ALL six criteria "
            "are demonstrated; until every checklist item below is "
            "ticked this asset cannot leave draft. If any criterion "
            "cannot be demonstrated, IAS 38 requires the expenditure "
            "to be recognised as an EXPENSE when incurred (research "
            "and non-qualifying development are never capitalised, "
            "IAS 38.54)."
        ),
    )
    dev_technical_feasibility = fields.Boolean(
        string="Technical feasibility demonstrated",
        help=(
            "IAS 38.57(a): the technical feasibility of completing the "
            "intangible asset so that it will be available for use or "
            "sale."
        ),
    )
    dev_intention_complete = fields.Boolean(
        string="Intention to complete",
        help=(
            "IAS 38.57(b): the intention to complete the intangible "
            "asset and use or sell it."
        ),
    )
    dev_ability_use_sell = fields.Boolean(
        string="Ability to use or sell",
        help="IAS 38.57(c): the ability to use or sell the intangible asset.",
    )
    dev_probable_benefits = fields.Boolean(
        string="Probable future economic benefits",
        help=(
            "IAS 38.57(d): how the intangible asset will generate "
            "probable future economic benefits (existence of a market "
            "or, if for internal use, its usefulness)."
        ),
    )
    dev_resources_available = fields.Boolean(
        string="Adequate resources available",
        help=(
            "IAS 38.57(e): the availability of adequate technical, "
            "financial and other resources to complete the development "
            "and to use or sell the intangible asset."
        ),
    )
    dev_reliable_measurement = fields.Boolean(
        string="Expenditure reliably measurable",
        help=(
            "IAS 38.57(f): the ability to measure reliably the "
            "expenditure attributable to the intangible asset during "
            "its development."
        ),
    )

    # ---- IAS 36 annual-test governance ----
    annual_test_overdue = fields.Boolean(
        string="Annual test overdue",
        default=False, copy=False, tracking=True,
        help=(
            "Set by the IAS 36 annual-test cron when this goodwill or "
            "indefinite-life intangible asset has no impairment test "
            "evidence (a CGU test run, or a posted impairment event) "
            "dated inside the current fiscal year once the company's "
            "annual test month has been reached. Cleared automatically "
            "when a test posts. Surfaces the IAS 36.10 exception list "
            "in the asset list and filters."
        ),
    )
    recoverable_amount_latest = fields.Monetary(
        string="Latest recoverable amount",
        readonly=True, copy=False, tracking=True,
        help=(
            "Most recent recoverable-amount measurement linked to this "
            "asset: stamped by a CGU impairment test (the member's "
            "post-test carrying amount when the unit was written down "
            "to its recoverable amount) or by a hand-keyed impairment "
            "or reversal that states its recoverable amount. IAS 36 "
            "does not permit a revaluation uplift to carry the asset "
            "above its recoverable amount, so the revaluation wizard "
            "caps uplifts against this measurement."
        ),
    )
    recoverable_amount_date = fields.Date(
        string="Recoverable amount date",
        readonly=True, copy=False, tracking=True,
        help="Measurement date of the latest recoverable amount.",
    )

    # ---- accounts and journal ----
    asset_account_id = fields.Many2one('account.account', string="Asset Account")
    depreciation_account_id = fields.Many2one(
        'account.account', string="Depreciation Expense Account",
    )
    accumulated_depreciation_account_id = fields.Many2one(
        'account.account', string="Accumulated Depreciation Account",
    )
    disposal_gain_account_id = fields.Many2one(
        'account.account', string="Disposal Gain Account",
    )
    disposal_loss_account_id = fields.Many2one(
        'account.account', string="Disposal Loss Account",
    )
    journal_id = fields.Many2one('account.journal', string="Depreciation Journal")

    currency_id = fields.Many2one(
        'res.currency', required=True,
        default=lambda self: self.env.company.currency_id,
    )
    company_id = fields.Many2one(
        'res.company', required=True,
        default=lambda self: self.env.company,
    )

    # ---- schedule and totals ----
    depreciation_line_ids = fields.One2many(
        'asset.depreciation.line', 'asset_id', copy=False,
    )

    # ---- IAS 16 component accounting ----
    parent_asset_id = fields.Many2one(
        'asset.asset', string="Parent Asset",
        ondelete='restrict',
        index=True,
        help=(
            "Parent asset this record is a component of. IAS 16 "
            "requires entities to depreciate significant components "
            "of an asset separately when their useful life or "
            "depreciation pattern differs from the parent (e.g. an "
            "aircraft engine vs the airframe, an HVAC system vs the "
            "building). The parent rolls up component NBV in display "
            "but each component carries its own schedule and posts "
            "its own depreciation."
        ),
    )
    component_ids = fields.One2many(
        'asset.asset', 'parent_asset_id',
        string="Components",
        help="Child components of this asset. Empty for leaf assets.",
    )
    component_count = fields.Integer(
        compute='_compute_component_totals', store=False,
        help="Number of direct child components.",
    )
    rolled_up_cost = fields.Monetary(
        compute='_compute_component_totals', store=False,
        currency_field='currency_id',
        help=(
            "This asset's acquisition_cost plus the sum of every "
            "component's acquisition_cost. Equals acquisition_cost "
            "for assets with no components."
        ),
    )
    rolled_up_nbv = fields.Monetary(
        compute='_compute_component_totals', store=False,
        currency_field='currency_id',
        help=(
            "This asset's net_book_value plus the sum of every "
            "component's net_book_value. Equals net_book_value "
            "for assets with no components."
        ),
    )

    # ---- AU low-value pool ----
    lvp_pool_id = fields.Many2one(
        'asset.lvp.pool',
        string="Low-Value Pool",
        ondelete='restrict',
        help=(
            "When set, this asset has been transferred to a low-value "
            "pool and is depreciated as part of the pool rather than "
            "individually. The asset's own schedule is frozen; the "
            "pool's schedule drives all subsequent depreciation. "
            "AU sites use this for assets under the AUD 1,000 "
            "low-value threshold."
        ),
    )
    lvp_opening_value = fields.Monetary(
        string="Pool Opening Adjustable Value",
        readonly=True, copy=False, currency_field='currency_id',
        help=(
            "Net book value captured at the moment this asset was "
            "transferred into its low-value pool (the 'opening adjustable "
            "value' that was reclassified into the pool asset account). "
            "The pool depreciates and reports on this base, not the gross "
            "acquisition cost, so the subledger stays aligned with the GL "
            "for an asset transferred in already partly depreciated."
        ),
    )
    lvp_allocation_date = fields.Date(
        string="Pool Allocation Date",
        readonly=True, copy=False,
        help=(
            "Date this asset was allocated (transferred) into its low-"
            "value pool. Drives the ATO first-year vs subsequent-year "
            "rate: the year of allocation attracts the 18.75% first-year "
            "rate, later years the 37.5% rate. Recorded independently of "
            "the in-service date so an asset transferred in a later year "
            "is rated on the correct base year and is not depreciated in "
            "the pool before it was ever transferred in."
        ),
    )
    total_depreciated = fields.Monetary(
        compute='_compute_totals', store=True,
    )
    net_book_value = fields.Monetary(
        compute='_compute_totals', store=True,
    )
    revaluation_adjustment = fields.Monetary(
        readonly=True, tracking=True,
        help=(
            "Cumulative signed revaluation applied to the carrying amount "
            "(positive = uplift, negative = downward revaluation). Held "
            "separately from acquisition_cost so historical cost, and the "
            "IAS 36.117 depreciated-cost ceiling derived from it, stay "
            "intact. net_book_value includes this adjustment."
        ),
    )
    revaluation_surplus = fields.Monetary(
        readonly=True, tracking=True,
        help=(
            "Cumulative revaluation surplus held in equity (the credited "
            "revaluation reserve balance attributable to this asset, per "
            "IAS 16.39-41). An uplift increases it; a subsequent downward "
            "revaluation first reverses it (IAS 16.40) and only the excess "
            "hits P&L; on disposal any remaining balance is recycled "
            "directly to retained earnings (IAS 16.41), never through P&L. "
            "Never negative."
        ),
    )
    revaluation_pl_decrease = fields.Monetary(
        readonly=True, tracking=True,
        help=(
            "Cumulative revaluation decrease previously recognised in P&L "
            "(the excess of a downward revaluation that could not be absorbed "
            "by the revaluation surplus, per IAS 16.40). A subsequent upward "
            "revaluation must first reverse this in P&L (credit to income) up "
            "to this balance before any remainder is credited to the "
            "revaluation surplus (IAS 16.39). Never negative."
        ),
    )
    next_post_date = fields.Date(compute='_compute_next_post')

    # ---- audit ----
    activated_at = fields.Datetime(readonly=True, tracking=True)
    activated_by_id = fields.Many2one('res.users', readonly=True)
    disposed_at = fields.Datetime(readonly=True, tracking=True)
    disposed_by_id = fields.Many2one('res.users', readonly=True)
    disposal_date = fields.Date(readonly=True, tracking=True)
    disposal_proceeds = fields.Monetary(readonly=True, tracking=True)
    disposal_partner_id = fields.Many2one('res.partner', readonly=True)
    disposal_move_id = fields.Many2one(
        'account.move', readonly=True, ondelete='restrict')
    acquisition_move_id = fields.Many2one(
        'account.move', string="Acquisition Entry", readonly=True,
        copy=False, ondelete='restrict',
        help="The capitalisation journal entry posted on activation.")

    notes = fields.Text()

    _sql_constraints = [
        # ('check_acquisition_cost', 'CHECK (acquisition_cost > 0)', 'Acquisition cost must be positive.'),
        ('check_salvage_le_cost', 'CHECK (salvage_value >= 0)', 'Salvage value cannot be negative.'),
        ('check_useful_life', "CHECK (method = 'manual' OR useful_life_months > 0)", 'Useful life must be greater than zero.'),
    ]

    # ---- compute ----

    @api.depends(
        'acquisition_cost', 'revaluation_adjustment',
        'depreciation_line_ids.amount', 'depreciation_line_ids.is_posted',
        'depreciation_line_ids.depreciation_date',
    )
    def _compute_totals(self):
        today = fields.Date.context_today(self)
        for asset in self:
            # Depreciation counts a line when it is posted, OR (for assets
            # that do not post journals) when its depreciation date has
            # elapsed. This lets accumulated depreciation and NBV reflect
            # the schedule dates even when journal entries stay in draft.
            if asset._should_post_journals():
                counted = asset.depreciation_line_ids.filtered(
                    lambda l: l.is_posted)
            else:
                counted = asset.depreciation_line_ids.filtered(
                    lambda l: l.is_posted
                    or (l.depreciation_date and l.depreciation_date <= today))
            asset.total_depreciated = sum(counted.mapped('amount'))
            asset.net_book_value = (
                asset.acquisition_cost
                - asset.total_depreciated
                + asset.revaluation_adjustment
            )

    @api.depends('depreciation_line_ids.is_posted',
                 'depreciation_line_ids.depreciation_date')
    def _compute_next_post(self):
        today = fields.Date.context_today(self)
        for asset in self:
            # The next posting date is the earliest schedule line that has
            # not yet been captured. For posting assets that means the next
            # unposted line; for non-posting (cash-basis) assets, where
            # lines never carry is_posted, it means the next line whose date
            # has not yet elapsed. Either way, filter out lines already
            # accounted for so the date advances over time instead of
            # always showing the very first line.
            if asset._should_post_journals():
                pending = asset.depreciation_line_ids.filtered(
                    lambda l: not l.is_posted)
            else:
                pending = asset.depreciation_line_ids.filtered(
                    lambda l: not l.is_posted and l.depreciation_date
                    and l.depreciation_date > today)
            asset.next_post_date = (
                min(pending.mapped('depreciation_date')) if pending else False
            )

    @api.depends(
        'component_ids', 'component_ids.acquisition_cost',
        'component_ids.net_book_value',
        'acquisition_cost', 'net_book_value',
    )
    def _compute_component_totals(self):
        for asset in self:
            children = asset.component_ids
            asset.component_count = len(children)
            asset.rolled_up_cost = (
                (asset.acquisition_cost or 0.0)
                + sum(children.mapped('acquisition_cost'))
            )
            asset.rolled_up_nbv = (
                (asset.net_book_value or 0.0)
                + sum(children.mapped('net_book_value'))
            )

    def action_view_components(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Components"),
            'res_model': 'asset.asset',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('parent_asset_id', '=', self.id)],
            'context': {'default_parent_asset_id': self.id},
        }

    # ---- onchange ----

    @api.onchange('category_id')
    def _onchange_category(self):
        if not self.category_id:
            return
        cat = self.category_id
        self.method = cat.method
        self.post_journals = cat.post_journals
        self.useful_life_months = cat.useful_life_months
        self.salvage_value = cat.salvage_rate * (self.acquisition_cost or 0.0)
        self.declining_factor = cat.declining_factor
        self.prorate_first_period = cat.prorate_first_period
        self.prorata_mode = cat.prorata_mode
        self.asset_account_id = cat.asset_account_id
        self.depreciation_account_id = cat.depreciation_account_id
        self.accumulated_depreciation_account_id = cat.accumulated_depreciation_account_id
        self.disposal_gain_account_id = cat.disposal_gain_account_id
        self.disposal_loss_account_id = cat.disposal_loss_account_id
        self.journal_id = cat.journal_id

    @api.onchange('acquisition_date')
    def _onchange_acquisition_date_default_in_service(self):
        """Default in_service_date to acquisition_date when empty.

        Most assets enter service on the day they are acquired; the
        common path is "buy a laptop today, start using it today".
        Pre-fill saves the user a duplicate date entry. We only fill
        when in_service_date is empty so a deferred-deployment case
        (asset in storage for weeks) is preserved.
        """
        for rec in self:
            if rec.acquisition_date and not rec.in_service_date:
                rec.in_service_date = rec.acquisition_date

    @api.onchange('acquisition_cost', 'salvage_value')
    def _onchange_cost_warn_negative_depreciable(self):
        """Warn when salvage exceeds cost (would yield negative
        depreciable base). The constraint blocks the save anyway,
        but a live warning during edit is friendlier than a UserError
        on Save.
        """
        for rec in self:
            if (rec.acquisition_cost
                    and rec.salvage_value
                    and rec.salvage_value > rec.acquisition_cost):
                return {
                    'warning': {
                        'title': "Salvage exceeds cost",
                        'message': (
                            "Salvage value %.2f is greater than "
                            "acquisition cost %.2f. The depreciable "
                            "base would be negative; saving will be "
                            "blocked." % (
                                rec.salvage_value, rec.acquisition_cost,
                            )
                        ),
                    }
                }

    @api.constrains('acquisition_date', 'in_service_date')
    def _check_service_after_acquisition(self):
        for asset in self:
            if (asset.acquisition_date and asset.in_service_date
                    and asset.in_service_date < asset.acquisition_date):
                raise ValidationError(_(
                    "Service date cannot be earlier than the acquisition "
                    "date.",
                ))

    @api.constrains('salvage_value', 'acquisition_cost')
    def _check_salvage(self):
        for asset in self:
            if asset.salvage_value > asset.acquisition_cost:
                raise ValidationError(_(
                    "Salvage value cannot exceed acquisition cost.",
                ))

    @api.constrains('serial_number', 'company_id')
    def _check_unique_serial(self):
        """Prevent two assets in the same company sharing a serial number.

        Blank serials are ignored (many assets legitimately have none).
        """
        for asset in self:
            serial = (asset.serial_number or '').strip()
            if not serial:
                continue
            duplicate = self.search_count([
                ('id', '!=', asset.id),
                ('serial_number', '=', asset.serial_number),
                ('company_id', '=', asset.company_id.id),
            ])
            if duplicate:
                raise ValidationError(_(
                    "An asset with serial number '%s' already exists.",
                ) % asset.serial_number)

    @api.constrains('asset_class', 'is_indefinite_life',
                    'dev_cost_capitalisation')
    def _check_ias38_class_flags(self):
        """The IAS 38 regimes only exist for intangible assets."""
        for asset in self:
            if asset.is_indefinite_life and asset.asset_class != 'intangible':
                raise ValidationError(_(
                    "Only an intangible asset (IAS 38) can have an "
                    "indefinite useful life. Tangible assets under IAS 16 "
                    "are always depreciated over a finite useful life.",
                ))
            if (asset.dev_cost_capitalisation
                    and asset.asset_class != 'intangible'):
                raise ValidationError(_(
                    "The development-cost capitalisation checklist (IAS "
                    "38.57) applies to intangible assets only. Set the "
                    "asset class to Intangible (IAS 38) first.",
                ))

    @api.constrains('is_indefinite_life', 'depreciation_line_ids')
    def _check_indefinite_no_schedule(self):
        """IAS 38.107: an indefinite-life intangible is not amortised.

        Blocks flipping is_indefinite_life on an asset that already
        carries schedule lines; the mirror guard on the line model
        blocks creating lines under an indefinite-life asset.
        """
        for asset in self:
            if asset.is_indefinite_life and asset.depreciation_line_ids:
                raise ValidationError(_(
                    "%(asset)s has an indefinite useful life; IAS 38.107 "
                    "prohibits amortising it, so it cannot carry a "
                    "depreciation schedule. Remove the schedule lines "
                    "(or clear the indefinite-life flag after a "
                    "finite-life reassessment per IAS 38.109).",
                    asset=asset.display_name,
                ))

    def _eh_is_indefinite_intangible(self):
        self.ensure_one()
        return self.asset_class == 'intangible' and self.is_indefinite_life

    _IAS38_57_CRITERIA = (
        ('dev_technical_feasibility', "technical feasibility (IAS 38.57(a))"),
        ('dev_intention_complete', "intention to complete (IAS 38.57(b))"),
        ('dev_ability_use_sell', "ability to use or sell (IAS 38.57(c))"),
        ('dev_probable_benefits',
         "probable future economic benefits (IAS 38.57(d))"),
        ('dev_resources_available',
         "adequate resources available (IAS 38.57(e))"),
        ('dev_reliable_measurement',
         "reliable measurement of expenditure (IAS 38.57(f))"),
    )

    def _check_ias38_dev_gate(self):
        """Capitalisation gate for development costs (IAS 38.57).

        An intangible flagged dev_cost_capitalisation cannot leave
        draft until all six IAS 38.57 criteria are ticked. When any
        criterion cannot be demonstrated, IAS 38 requires the
        expenditure to be expensed as incurred, not capitalised.
        """
        for asset in self:
            if not asset.dev_cost_capitalisation:
                continue
            missing = [
                label for field_name, label in self._IAS38_57_CRITERIA
                if not asset[field_name]
            ]
            if missing:
                raise UserError(_(
                    "%(asset)s is a capitalised development cost but the "
                    "IAS 38.57 capitalisation criteria are not all "
                    "demonstrated. Missing: %(missing)s. IAS 38 permits "
                    "capitalising development expenditure only when every "
                    "criterion is met; otherwise recognise it as an "
                    "expense when incurred.",
                    asset=asset.display_name,
                    missing='; '.join(missing),
                ))

    # ---- create ----

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                seq = self.env['ir.sequence'].next_by_code('asset.asset') or '/'
                vals['name'] = seq
            # Auto-generate the asset code from the category sequence when
            # no code was supplied. Category is mandatory, so it is present.
            if vals.get('category_id'):
                category = self.env['asset.category'].browse(
                    vals['category_id'])
                if not vals.get('code') and category.sequence_id:
                    vals['code'] = category.sequence_id.next_by_id()
                # Pull posting config from the category when the creating
                # path (e.g. acquisition request) did not supply it, so the
                # registry asset carries its accounts/journal.
                cat_field_map = {
                    'asset_account_id': category.asset_account_id.id,
                    'depreciation_account_id':
                        category.depreciation_account_id.id,
                    'accumulated_depreciation_account_id':
                        category.accumulated_depreciation_account_id.id,
                    'disposal_gain_account_id':
                        category.disposal_gain_account_id.id,
                    'disposal_loss_account_id':
                        category.disposal_loss_account_id.id,
                    'journal_id': category.journal_id.id,
                }
                for fname, cat_val in cat_field_map.items():
                    if not vals.get(fname) and cat_val:
                        vals[fname] = cat_val
        return super().create(vals_list)

    # Cost inputs that fix the depreciable base. Once any schedule line has
    # posted they are frozen: editing them would silently re-base the carrying
    # amount and every remaining charge away from what has already been booked
    # to the ledger. A change of cost must go through revaluation.
    _FROZEN_AFTER_POST = ('acquisition_cost', 'salvage_value')

    def write(self, vals):
        frozen = [f for f in self._FROZEN_AFTER_POST if f in vals]
        if frozen:
            posted = self.filtered(
                lambda a: any(a.depreciation_line_ids.mapped('is_posted')))
            if posted:
                raise UserError(_(
                    "Cost inputs (%(fields)s) are frozen once depreciation has "
                    "posted; the depreciable base cannot be re-based under the "
                    "ledger. Use the revaluation wizard to change the carrying "
                    "amount.",
                    fields=', '.join(frozen)))
        return super().write(vals)

    def unlink(self):
        # An asset that has posted depreciation, or a disposal move, carries
        # a posting-move link (its lines' JEs and the disposal_move_id);
        # deleting the master would orphan a posted GL entry. Block it. A
        # draft asset with no posted line and no disposal move stays deletable.
        posted = self.filtered(
            lambda a: any(a.depreciation_line_ids.mapped('is_posted'))
            or a.disposal_move_id)
        if posted:
            raise UserError(_(
                "An asset with posted depreciation or a disposal entry "
                "cannot be deleted; its journal entries would be orphaned. "
                "Dispose of it instead."))
        return super().unlink()

    # ---- transitions ----

    def action_compute_schedule(self):
        """Generate (or regenerate) the depreciation schedule.

        Only allowed in draft. Wipes any existing draft (unposted) lines.
        Posted lines are preserved and the schedule resumes from the
        last posted line.
        """
        for asset in self:
            if asset.state not in ('draft', 'approved'):
                raise UserError(_(
                    "Schedule can only be (re)generated while the asset "
                    "is in draft or approved state.",
                ))
            if asset.is_under_construction:
                raise UserError(_(
                    "Asset %s is under construction; capitalise it "
                    "before computing the schedule.",
                ) % asset.display_name)
            if asset._eh_is_indefinite_intangible():
                raise UserError(_(
                    "%s has an indefinite useful life; IAS 38.107 "
                    "prohibits amortisation, so no schedule is generated. "
                    "The asset is instead subject to a mandatory annual "
                    "impairment test (IAS 36.10).",
                ) % asset.display_name)
            asset._wipe_unposted_lines()
            asset._build_schedule()

    def action_capitalise(self, capitalisation_date=None):
        """Capitalise an asset under construction.

        Sets in_service_date to capitalisation_date (defaults to today),
        flips is_under_construction off, posts a balanced JE moving
        the carrying amount from auc_account_id to asset_account_id
        when both are configured, generates the schedule, and
        activates the asset.

        Refuses to run when:
          * is_under_construction is False (nothing to capitalise).
          * acquisition_cost is zero (no carrying amount to transfer).
        """
        self = self._eh_workflow_action()
        for asset in self:
            if not asset.is_under_construction:
                raise UserError(_(
                    "Asset %s is not under construction.",
                ) % asset.display_name)
            if not asset.acquisition_cost:
                raise UserError(_(
                    "Asset %s has no carrying amount to capitalise.",
                ) % asset.display_name)
            asset._check_ias38_dev_gate()
            cap_date = (
                capitalisation_date
                or fields.Date.context_today(self)
            )
            asset.in_service_date = cap_date
            asset.is_under_construction = False
            # Post the AUC -> asset transfer JE when both accounts and
            # a journal are configured. Sites that prefer to reclassify
            # the carrying amount manually can leave auc_account_id
            # blank; in that case we skip the JE and rely on the user
            # to make the reclassification entry by hand.
            if asset.auc_account_id and asset.asset_account_id and asset.journal_id:
                asset._eh_post_auc_capitalisation_move(cap_date)
            # Generate schedule + activate so the cron starts posting.
            # An indefinite-life intangible (IAS 38.107) carries no
            # amortisation schedule; it activates schedule-less and is
            # covered by the annual impairment-test cron instead.
            asset._wipe_unposted_lines()
            if not asset._eh_is_indefinite_intangible():
                asset._build_schedule()
                asset._validate_posting_setup()
            asset.write({
                'state': 'running',
                'activated_at': fields.Datetime.now(),
                'activated_by_id': self.env.user.id,
                'capitalised_at': fields.Datetime.now(),
                'capitalised_by_id': self.env.user.id,
            })
            asset.message_post(body=_(
                "Capitalised on %(date)s. Depreciation schedule "
                "generated; the cron will post due lines from the "
                "next pass.",
                date=cap_date,
            ))
        return True

    def _eh_post_auc_capitalisation_move(self, cap_date):
        """Move the carrying amount from AUC holding to the asset account."""
        self.ensure_one()
        # No ledger posting unless this asset is configured to post journals.
        if not self._should_post_journals():
            return False
        label = _("Capitalisation %s") % self.display_name
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'eh_sealed': True,
            'journal_id': self.journal_id.id,
            'date': cap_date,
            'ref': self.name,
            'line_ids': [
                (0, 0, {
                    'name': label,
                    'account_id': self.asset_account_id.id,
                    'debit': self.acquisition_cost,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': label,
                    'account_id': self.auc_account_id.id,
                    'debit': 0.0,
                    'credit': self.acquisition_cost,
                }),
            ],
        })
        move.action_post()
        return move

    def action_activate(self):
        self = self._eh_workflow_action()
        for asset in self:
            if asset.state not in ('draft', 'approved'):
                raise UserError(_(
                    "Only draft or approved assets can be activated.",
                ))
            if asset.is_under_construction:
                raise UserError(_(
                    "Asset %s is under construction; capitalise it "
                    "first via action_capitalise.",
                ) % asset.display_name)
            asset._check_ias38_dev_gate()
            if asset._eh_is_indefinite_intangible():
                # IAS 38.107: no amortisation schedule.
                pass
            else:
                if not asset.depreciation_line_ids:
                    asset._build_schedule()
            # Acquisition capitalisation entry posts for EVERY asset on
            # activation, so the asset account balance reflects the
            # acquisition cost. Requires category accounts + journal.
            asset._post_acquisition_entry()
            # Depreciation journal entries are always created as DRAFT.
            # They are posted later only when the asset posts journals.
            asset._create_depreciation_drafts()
            asset.write({
                'state': 'running',
                'activated_at': fields.Datetime.now(),
                'activated_by_id': self.env.user.id,
            })

    def _budget_segment_ids(self):
        """Return the analytic-account ids carried on this asset's segment
        fields (segment1..segment10), skipping the empty ones.

        These are the same analytic accounts the budget lines are keyed on,
        so stamping them onto a move line's analytic_distribution lets the
        budget-control check match the line against the correct budget line.
        """
        self.ensure_one()
        seg_ids = []
        for i in range(1, 11):
            seg = self[f'segment{i}'] if f'segment{i}' in self._fields \
                else False
            if seg:
                seg_ids.append(seg.id)
        # NOTE: budget lines are keyed on account + segment1..segment10 ONLY.
        # Location fields (province/district/sub-district/village) are NOT
        # part of the budget key and must NOT enter the analytic
        # distribution, so they are deliberately excluded here.
        return seg_ids

    def _budget_analytic_distribution(self):
        """Build an analytic_distribution dict from this asset's segments,
        suitable for a move line that must be checked/consumed against the
        budget. Returns False when no segment is set (so callers can leave
        the line untouched)."""
        self.ensure_one()
        seg_ids = self._budget_segment_ids()
        if not seg_ids:
            return False
        # Odoo stores analytic_distribution keys as a comma-joined string of
        # analytic ids (one per distinct plan). Use a single combined key so
        # Odoo keeps all of them; the budget check then splits the key on
        # comma and unions the ids -> {seg_ids}.
        key = ",".join(str(sid) for sid in sorted(set(seg_ids)))
        return {key: 100.0}

    def _acquisition_accounts(self):
        """Return (journal, asset_account, counterpart) from the category,
        raising a clear error if any is missing."""
        self.ensure_one()
        cat = self.category_id
        journal = self.journal_id or cat.journal_id
        asset_account = self.asset_account_id or cat.asset_account_id
        counterpart = cat.acquisition_counterpart_account_id
        missing = []
        if not journal:
            missing.append(_("Depreciation Journal"))
        if not asset_account:
            missing.append(_("Asset Account"))
        if not counterpart:
            missing.append(_("Acquisition Counterpart Account"))
        if missing:
            raise UserError(_(
                "Cannot activate %(asset)s: configure the following on the "
                "category '%(cat)s': %(fields)s.",
                asset=self.display_name, cat=cat.display_name,
                fields=", ".join(missing),
            ))
        return journal, asset_account, counterpart

    def _post_acquisition_entry(self):
        """Post the acquisition capitalisation entry (Dr Asset / Cr
        counterpart = acquisition cost) for every asset on activation.

        The acquisition journal entry is only created for assets whose
        source is 'manual' or 'state_system'. Assets from other sources
        (e.g. procurement, project) are capitalised through their own
        upstream accounting flow, so posting a second entry here would
        double-count; those are skipped."""
        self.ensure_one()
        if 'source' in self._fields and self.source not in (
                'manual', 'state_system'):
            return False
        if self.acquisition_move_id:
            return self.acquisition_move_id
        journal, asset_account, counterpart = self._acquisition_accounts()
        cost = self.acquisition_cost
        # Analytic distribution derived from the asset's segments. The
        # budget-control check reads the counterpart (expense) line's
        # analytic_distribution and matches it against the budget line's
        # segments; without it the line matches no budget line and posting
        # fails with "No matching budget line found."
        analytic_distribution = self._budget_analytic_distribution()
        counterpart_line_vals = {
            'name': _("Acquisition counterpart %s", self.display_name),
            'account_id': counterpart.id,
            'debit': 0.0, 'credit': cost,
            'partner_id': self.partner_id.id or False,
        }
        if analytic_distribution:
            counterpart_line_vals['analytic_distribution'] = \
                analytic_distribution
        move_vals = {
            'move_type': 'entry',
            'date': self.in_service_date or self.acquisition_date
            or fields.Date.context_today(self),
            'journal_id': journal.id,
            'ref': _("Asset acquisition %s", self.display_name),
            'line_ids': [
                (0, 0, {
                    'name': _("Asset capitalisation %s", self.display_name),
                    'account_id': asset_account.id,
                    'debit': cost, 'credit': 0.0,
                    'partner_id': self.partner_id.id or False,
                }),
                (0, 0, counterpart_line_vals),
            ],
        }
        if 'segment1' in self.env['account.move']._fields and self.segment1:
            move_vals['segment1'] = self.segment1.id
        move = self.env['account.move'].create(move_vals)

        # Odoo strips analytic ids whose plan is "optional" for this line, so
        # a normal write keeps only some segments. The budget check needs ALL
        # of the asset's segments. Write the full distribution to the stored
        # column, then prime the ORM cache with the same value (WITHOUT
        # invalidating, which would recompute and strip it again) so the
        # budget check - which runs inside action_post() before Odoo
        # re-sanitizes - reads exactly what we intend.
        if analytic_distribution:
            counterpart_lines = move.line_ids.filtered(
                lambda l: l.account_id.id == counterpart.id)
            for ml in counterpart_lines:
                self.env.cr.execute(
                    "UPDATE account_move_line "
                    "SET analytic_distribution = %s::jsonb WHERE id = %s",
                    [json.dumps(analytic_distribution), ml.id],
                )
                # Prime the cache so a read returns our value as-is.
                self.env.cache.set(
                    ml, ml._fields['analytic_distribution'],
                    analytic_distribution)

        move.action_post()
        self.acquisition_move_id = move.id
        return move

    def _create_depreciation_drafts(self):
        """Create DRAFT journal entries for all ELAPSED depreciation lines
        (date passed) at activation. Future lines get their draft later,
        when they come due (via Post Due Lines / cron)."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        for line in self.depreciation_line_ids:
            if line.move_id:
                continue
            if not line.depreciation_date or line.depreciation_date > today:
                continue
            self._create_depreciation_draft_for_line(line)

    def _depreciation_accounts(self):
        """Return (journal, dep_account, acc_account) for depreciation
        entries, raising a clear error if any is missing."""
        self.ensure_one()
        cat = self.category_id
        journal = self.journal_id or cat.journal_id
        dep_account = self.depreciation_account_id \
            or cat.depreciation_account_id
        acc_account = self.accumulated_depreciation_account_id \
            or cat.accumulated_depreciation_account_id
        if not (journal and dep_account and acc_account):
            raise UserError(_(
                "Cannot create depreciation entries for %(asset)s: configure "
                "Depreciation Journal, Depreciation Expense Account and "
                "Accumulated Depreciation Account on the category '%(cat)s'.",
                asset=self.display_name, cat=cat.display_name,
            ))
        return journal, dep_account, acc_account

    def _create_depreciation_draft_for_line(self, line):
        """Create the DRAFT journal entry for one depreciation line, and
        post it if the asset is configured to post journals."""
        self.ensure_one()
        if line.move_id:
            return line.move_id
        journal, dep_account, acc_account = self._depreciation_accounts()
        move_vals = {
            'move_type': 'entry',
            'date': line.depreciation_date,
            'journal_id': journal.id,
            'ref': _("Depreciation %(asset)s %(date)s",
                     asset=self.display_name,
                     date=line.depreciation_date),
            'line_ids': [
                (0, 0, {
                    'name': _("Depreciation %s", self.display_name),
                    'account_id': dep_account.id,
                    'debit': line.amount, 'credit': 0.0,
                }),
                (0, 0, {
                    'name': _("Accumulated depreciation %s",
                              self.display_name),
                    'account_id': acc_account.id,
                    'debit': 0.0, 'credit': line.amount,
                }),
            ],
        }
        if 'segment1' in self.env['account.move']._fields and self.segment1:
            move_vals['segment1'] = self.segment1.id
        move = self.env['account.move'].create(move_vals)
        # Post only when this asset posts journals; else leave DRAFT.
        if self._should_post_journals():
            move.action_post()
            line._eh_workflow_write({
                'is_posted': True,
                'posted_at': fields.Datetime.now(),
                'posted_by_id': self.env.user.id,
                'move_id': move.id,
            })
        else:
            line._eh_workflow_write({'move_id': move.id})
        return move

    def action_pause(self):
        self = self._eh_workflow_action()
        for asset in self:
            if asset.state != 'running':
                raise UserError(_(
                    "Only running assets can be paused.",
                ))
            asset.state = 'paused'

    def action_resume(self):
        self = self._eh_workflow_action()
        for asset in self:
            if asset.state != 'paused':
                raise UserError(_(
                    "Only paused assets can be resumed.",
                ))
            asset.state = 'running'

    def action_set_to_draft(self):
        self = self._eh_workflow_action()
        for asset in self:
            if asset.state == 'disposed':
                raise UserError(_(
                    "Disposed assets cannot return to draft.",
                ))
            if any(asset.depreciation_line_ids.mapped('is_posted')):
                raise UserError(_(
                    "Cannot return to draft once any depreciation line "
                    "has been posted.",
                ))
            asset.state = 'draft'

    def action_open_revalue_wizard(self):
        self.ensure_one()
        if self.state not in ('running', 'paused'):
            raise UserError(_(
                "Revaluation requires a running or paused asset.",
            ))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'asset.revalue.wizard',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_asset_id': self.id},
        }

    def action_open_dispose_wizard(self):
        self.ensure_one()
        if self.state in ('disposed',):
            raise UserError(_(
                "Asset is already disposed.",
            ))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'asset.dispose.wizard',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_asset_id': self.id},
        }

    def action_post_due_lines(self):
        """Force post all depreciation lines whose date is today or earlier."""
        today = fields.Date.context_today(self)
        for asset in self:
            if asset.state not in ('running',):
                continue
            due = asset.depreciation_line_ids.filtered(
                lambda l: not l.is_posted and l.depreciation_date <= today,
            ).sorted('depreciation_date')
            for line in due:
                line.action_post()
            asset._maybe_mark_fully_depreciated()

    # ---- helpers ----

    def _wipe_unposted_lines(self):
        self.ensure_one()
        unposted = self.depreciation_line_ids.filtered(lambda l: not l.is_posted)
        unposted.unlink()

    def _should_post_journals(self):
        """Whether this asset posts journals to the ledger.

        Posting happens only when the category opts in (post_journals) AND
        the company is not in global cash-basis mode. Off by default, which
        matches the cash-basis government use case.
        """
        self.ensure_one()
        if self.company_id.asset_cash_basis:
            return False
        return self.post_journals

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
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for node in arch.xpath("//field"):
            field_name = node.get('name')
            if not field_name or not field_name.startswith('segment'):
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1,
            )
            if not plan or plan not in company_allowed_plans:
                node.set('invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
            node.set('string', plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(
                user, allowed_field, self.env['account.analytic.account'],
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
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res
    def _apply_revaluation(self, direction, amount, revalue_date=None,
                           counterpart_account=None,
                           revaluation_reserve_account=None,
                           revaluation_income_account=None, notes=None):
        """Apply a revaluation to this asset (carrying value + schedule).

        Reusable core shared by the inline wizard and the approvable
        asset.revalue record. Cash-basis: no journal is posted; the
        carrying amount is adjusted and the remaining schedule rebuilt.
        """
        self.ensure_one()
        asset = self
        if asset.state not in ('running', 'paused', 'fully_depreciated'):
            raise UserError(_(
                "Revaluation requires a running, paused or fully "
                "depreciated asset.",
            ))
        if (amount or 0.0) <= 0:
            raise UserError(_("Revaluation amount must be positive."))
        post_journals = asset._should_post_journals()
        if post_journals:
            asset._validate_posting_setup()
            if not asset.asset_account_id:
                raise UserError(_(
                    "Asset is missing the Asset Account; cannot revalue.",
                ))

        currency = asset.currency_id
        dr_to_reserve = 0.0
        cr_to_pl = 0.0
        lines = []
        if direction == 'uplift':
            prior_decrease = asset.revaluation_pl_decrease or 0.0
            cr_to_pl = currency.round(min(amount, prior_decrease))
            cr_to_surplus = currency.round(amount - cr_to_pl)
            income_account = (
                revaluation_income_account or counterpart_account)
            if post_journals:
                lines = [(0, 0, {
                    'name': _("Asset uplift %s", asset.display_name),
                    'account_id': asset.asset_account_id.id,
                    'debit': amount, 'credit': 0.0,
                })]
                if cr_to_pl > 0 and income_account:
                    lines.append((0, 0, {
                        'name': _("Revaluation decrease reversal %s",
                                  asset.display_name),
                        'account_id': income_account.id,
                        'debit': 0.0, 'credit': cr_to_pl,
                    }))
                if cr_to_surplus > 0 and counterpart_account:
                    lines.append((0, 0, {
                        'name': _("Revaluation reserve %s",
                                  asset.display_name),
                        'account_id': counterpart_account.id,
                        'debit': 0.0, 'credit': cr_to_surplus,
                    }))
        else:
            surplus = asset.revaluation_surplus or 0.0
            dr_to_reserve = currency.round(min(amount, surplus))
            dr_to_pl = currency.round(amount - dr_to_reserve)
            reserve_account = (
                revaluation_reserve_account or counterpart_account)
            if post_journals:
                if dr_to_reserve > 0 and reserve_account:
                    lines.append((0, 0, {
                        'name': _("Revaluation surplus reversal %s",
                                  asset.display_name),
                        'account_id': reserve_account.id,
                        'debit': dr_to_reserve, 'credit': 0.0,
                    }))
                if dr_to_pl > 0 and counterpart_account:
                    lines.append((0, 0, {
                        'name': _("Asset devaluation %s", asset.display_name),
                        'account_id': counterpart_account.id,
                        'debit': dr_to_pl, 'credit': 0.0,
                    }))
                lines.append((0, 0, {
                    'name': _("Asset reduction %s", asset.display_name),
                    'account_id': asset.asset_account_id.id,
                    'debit': 0.0, 'credit': amount,
                }))

        if post_journals and lines:
            move = self.env['account.move'].create({
                'move_type': 'entry',
                'date': revalue_date or fields.Date.context_today(self),
                'journal_id': asset.journal_id.id,
                'ref': _("Revaluation %s", asset.display_name),
                'line_ids': lines,
            })
            move.action_post()

        sign = 1 if direction == 'uplift' else -1
        new_carrying = asset.net_book_value + sign * amount
        if new_carrying <= asset.salvage_value:
            raise UserError(_(
                "Revaluation would reduce the carrying amount below "
                "salvage value.",
            ))
        unposted = asset.depreciation_line_ids.filtered(
            lambda l: not l.is_posted)
        remaining_periods = len(unposted)
        if not remaining_periods:
            raise UserError(_(
                "No remaining periods to absorb the revaluation.",
            ))
        unposted.unlink()
        if direction == 'uplift':
            new_surplus = (
                (asset.revaluation_surplus or 0.0) + (amount - cr_to_pl))
            new_pl_decrease = (asset.revaluation_pl_decrease or 0.0) - cr_to_pl
        else:
            new_surplus = (asset.revaluation_surplus or 0.0) - dr_to_reserve
            new_pl_decrease = (
                (asset.revaluation_pl_decrease or 0.0) + dr_to_pl)
        asset.write({
            'revaluation_adjustment': (
                asset.revaluation_adjustment + sign * amount),
            'revaluation_surplus': currency.round(new_surplus),
            'revaluation_pl_decrease': currency.round(new_pl_decrease),
        })
        asset._build_remaining_schedule(remaining_periods)
        asset.message_post(
            body=_("%(dir)s of %(amt)s applied: %(notes)s",
                   dir=direction, amt=amount, notes=notes or '/'),
        )

    def _apply_disposal(self, disposal_date, proceeds=0.0, partner=None,
                        cash_account=None, revaluation_reserve_account=None,
                        retained_earnings_account=None, notes=None):
        """Dispose this asset (carrying reversal + state).

        Reusable core shared by the inline wizard and the approvable
        asset.dispose record. Cash-basis: no journal is posted; the asset
        is marked disposed and remaining schedule lines dropped.
        """
        self.ensure_one()
        asset = self
        if asset.state == 'disposed':
            raise UserError(_("Asset is already disposed."))
        proceeds = proceeds or 0.0
        post_journals = asset._should_post_journals()
        if post_journals:
            asset._validate_posting_setup()
            if proceeds > 0 and not cash_account:
                raise UserError(_(
                    "Provide a proceeds account when proceeds is greater "
                    "than zero.",
                ))

        accumulated = asset.total_depreciated
        cost = asset.acquisition_cost
        currency = asset.currency_id
        nbv = asset.net_book_value
        gain_loss = currency.round(proceeds - nbv) if currency \
            else proceeds - nbv

        lines = []
        if post_journals:
            if proceeds > 0:
                lines.append((0, 0, {
                    'name': _("Disposal proceeds %s", asset.display_name),
                    'account_id': cash_account.id,
                    'partner_id': partner.id if partner else False,
                    'debit': proceeds, 'credit': 0.0,
                }))
            if accumulated > 0:
                lines.append((0, 0, {
                    'name': _("Accumulated depreciation reversal %s",
                              asset.display_name),
                    'account_id': asset.accumulated_depreciation_account_id.id,
                    'debit': accumulated, 'credit': 0.0,
                }))
            if gain_loss > 0:
                if not asset.disposal_gain_account_id:
                    raise UserError(_(
                        "Asset gain on disposal: configure a Disposal Gain "
                        "account on the asset or its category.",
                    ))
                lines.append((0, 0, {
                    'name': _("Gain on disposal %s", asset.display_name),
                    'account_id': asset.disposal_gain_account_id.id,
                    'debit': 0.0, 'credit': gain_loss,
                }))
            elif gain_loss < 0:
                if not asset.disposal_loss_account_id:
                    raise UserError(_(
                        "Asset loss on disposal: configure a Disposal Loss "
                        "account on the asset or its category.",
                    ))
                lines.append((0, 0, {
                    'name': _("Loss on disposal %s", asset.display_name),
                    'account_id': asset.disposal_loss_account_id.id,
                    'debit': abs(gain_loss), 'credit': 0.0,
                }))
            if asset.asset_account_id:
                gross_asset = currency.round(
                    cost + asset.revaluation_adjustment) if currency \
                    else cost + asset.revaluation_adjustment
                lines.append((0, 0, {
                    'name': _("Asset cost reversal %s", asset.display_name),
                    'account_id': asset.asset_account_id.id,
                    'debit': 0.0 if gross_asset >= 0 else -gross_asset,
                    'credit': gross_asset if gross_asset >= 0 else 0.0,
                }))
            else:
                raise UserError(_(
                    "Asset is missing the Asset Account; cannot reverse the "
                    "capitalised cost on disposal.",
                ))

        move = False
        if post_journals and lines:
            move = self.env['account.move'].create({
                'move_type': 'entry',
                'date': disposal_date,
                'journal_id': asset.journal_id.id,
                'ref': _("Disposal %s", asset.display_name),
                'line_ids': lines,
            })
            move.action_post()

        unposted = asset.depreciation_line_ids.filtered(
            lambda l: not l.is_posted)
        unposted.unlink()

        disposal_vals = {
            'state': 'disposed',
            'disposed_at': fields.Datetime.now(),
            'disposed_by_id': self.env.user.id,
            'disposal_date': disposal_date,
            'disposal_proceeds': proceeds,
            'disposal_partner_id': partner.id if partner else False,
            'disposal_move_id': move.id if move else False,
        }
        asset._eh_workflow_write(disposal_vals)
        if notes:
            asset.message_post(body=_("Disposal notes: %s", notes))
        return gain_loss

    def _validate_posting_setup(self):
        """Verify the accounts and journal needed to post this schedule.

        Deferred revenue and deferred expense assets require both an
        asset/liability holding account (asset_account_id) and a P/L
        recognition account (depreciation_account_id), but not an
        accumulated_depreciation_account_id since the balance sheet
        leg is the holding account itself, not a contra account.
        """
        self.ensure_one()
        missing = []
        if not self.journal_id:
            missing.append(_("Depreciation Journal"))
        if self.deferred_type == 'asset':
            if not self.depreciation_account_id:
                missing.append(_("Depreciation Expense Account"))
            if not self.accumulated_depreciation_account_id:
                missing.append(_("Accumulated Depreciation Account"))
        elif self.deferred_type == 'deferred_revenue':
            if not self.asset_account_id:
                missing.append(_("Deferred Revenue Liability Account"))
            if not self.depreciation_account_id:
                missing.append(_("Revenue Recognition Account"))
        elif self.deferred_type == 'deferred_expense':
            if not self.asset_account_id:
                missing.append(_("Prepaid Expense Asset Account"))
            if not self.depreciation_account_id:
                missing.append(_("Expense Recognition Account"))
        if missing:
            raise UserError(_(
                "Asset %(asset)s is missing posting setup: %(missing)s.",
                asset=self.display_name,
                missing=", ".join(missing),
            ))

    def _build_schedule(self):
        self.ensure_one()
        Line = self.env['asset.depreciation.line']
        rows = self._generate_schedule_rows()
        for row in rows:
            Line.create({
                'asset_id': self.id,
                'sequence': row['sequence'],
                'depreciation_date': row['date'],
                'amount': row['amount'],
                'accumulated': row['accumulated'],
                'remaining_value': row['remaining'],
            })

    def _generate_schedule_rows(self):
        """Compute the depreciation schedule as a list of dicts.

        Output:
          [{sequence, date, amount, accumulated, remaining}, ...]
        Pure function: does not write to DB.

        is_instant_write_off short-circuits to a single line for the
        full depreciable amount on the in-service date's month-end,
        regardless of method or useful life.
        """
        self.ensure_one()
        if self.method == 'manual':
            return []
        depreciable = self.acquisition_cost - self.salvage_value
        if depreciable <= 0:
            return []
        if self.is_instant_write_off:
            return self._schedule_instant_write_off(depreciable)
        if self.method in ('straight_line', 'prime_cost'):
            return self._schedule_straight_line(depreciable)
        if self.method in ('reducing_balance', 'diminishing_value'):
            return self._schedule_reducing_balance(depreciable)
        if self.method == 'units_of_production':
            return self._schedule_uop(depreciable)
        return []

    def _schedule_instant_write_off(self, depreciable):
        """One-shot full write-off in the first period.

        AU instant-asset-write-off and similar fast-deduction regimes
        depreciate the entire eligible amount in the year of acquisition.
        We post a single line at the in-service month-end so the GL
        impact is immediate; the cron picks it up on its next pass.
        """
        amount = self.currency_id.round(depreciable)
        return [{
            'sequence': 1,
            'date': self._first_period_date(),
            'amount': amount,
            'accumulated': amount,
            'remaining': self.currency_id.round(
                self.acquisition_cost - amount,
            ),
        }]

    def _schedule_straight_line(self, depreciable):
        rows = []
        months = self.useful_life_months
        per_period = depreciable / months
        accumulated = 0.0
        period_date = self._first_period_date()
        for n in range(1, months + 1):
            if n == 1:
                amount = self._first_period_amount(per_period)
            elif n == months:
                amount = depreciable - accumulated
            else:
                amount = per_period
            amount = self.currency_id.round(amount)
            accumulated = self.currency_id.round(accumulated + amount)
            remaining = self.currency_id.round(
                self.acquisition_cost - accumulated,
            )
            rows.append({
                'sequence': n,
                'date': period_date,
                'amount': amount,
                'accumulated': accumulated,
                'remaining': remaining,
            })
            period_date = self._next_period_end(period_date)
        return rows

    def _schedule_reducing_balance(self, depreciable):
        rows = []
        months = self.useful_life_months
        years = max(1, months / 12.0)
        sl_rate_per_year = 1.0 / years
        rate_per_year = self.declining_factor * sl_rate_per_year
        rate_per_period = rate_per_year / 12.0
        # Floor switch: when straight line on remaining balance exceeds
        # reducing balance, switch to straight line for the rest.
        accumulated = 0.0
        nbv = self.acquisition_cost
        period_date = self._first_period_date()
        for n in range(1, months + 1):
            remaining_periods = months - n + 1
            sl_amount = max(0.0, (nbv - self.salvage_value) / remaining_periods)
            rb_amount = max(0.0, (nbv - self.salvage_value)) * rate_per_period
            amount = max(rb_amount, sl_amount)
            if n == 1:
                amount = self._first_period_amount(amount)
            if n == months:
                amount = depreciable - accumulated
            amount = max(0.0, self.currency_id.round(amount))
            if accumulated + amount > depreciable:
                amount = self.currency_id.round(depreciable - accumulated)
            accumulated = self.currency_id.round(accumulated + amount)
            nbv = self.acquisition_cost - accumulated
            rows.append({
                'sequence': n,
                'date': period_date,
                'amount': amount,
                'accumulated': accumulated,
                'remaining': self.currency_id.round(nbv),
            })
            period_date = self._next_period_end(period_date)
            if accumulated >= depreciable:
                break
        return rows

    def _schedule_uop(self, depreciable):
        # Units of production depreciation is a preview method: usage
        # recording is not yet implemented, so a schedule cannot be
        # generated. Block activation with a clear message rather than
        # emitting a zero amount placeholder schedule.
        raise UserError(_(
            "Units of Production depreciation is a preview method and is "
            "not yet available. Choose Straight Line or Reducing Balance "
            "for the primary GL book, or use an additional book for a "
            "parallel method."
        ))

    def _first_period_date(self):
        d = self.in_service_date
        return self._month_end(d)

    @staticmethod
    def _month_end(d):
        last = calendar.monthrange(d.year, d.month)[1]
        return date(d.year, d.month, last)

    def _next_period_end(self, d):
        nxt = d + relativedelta(months=1)
        return self._month_end(nxt)

    def _first_period_prorated_amount(self, full_period_amount):
        """Compute the prorated first period amount based on days in service."""
        d = self.in_service_date
        last = calendar.monthrange(d.year, d.month)[1]
        days_in_service = last - d.day + 1
        if last <= 0:
            return full_period_amount
        return full_period_amount * (days_in_service / float(last))

    def _first_period_amount(self, base):
        """First-period charge for the effective prorata mode.

        Mode resolves from prorata_mode when set, otherwise from the
        legacy prorate_first_period switch (True -> daily, False -> none),
        so existing assets keep their schedule unchanged.
        """
        mode = self.prorata_mode or (
            'daily' if self.prorate_first_period else 'none')
        if mode == 'none':
            return base
        if mode == 'half':
            return base / 2.0
        return self._first_period_prorated_amount(base)

    def _build_remaining_schedule(self, periods):
        """Build a fresh straight line schedule over `periods` periods on
        the current net book value. Used by the revaluation wizard to
        re-amortise the post-revaluation NBV across the remaining
        useful life. Sequence numbers continue from the last posted line.
        """
        self.ensure_one()
        Line = self.env['asset.depreciation.line']
        depreciable = self.net_book_value - self.salvage_value
        if depreciable <= 0 or periods <= 0:
            return
        per_period = depreciable / periods
        posted = self.depreciation_line_ids.filtered(lambda l: l.is_posted)
        last_seq = max(posted.mapped('sequence')) if posted else 0
        last_date = (
            max(posted.mapped('depreciation_date')) if posted
            else self.in_service_date
        )
        accumulated_after_posted = sum(posted.mapped('amount'))
        period_date = self._next_period_end(last_date)
        for i in range(1, periods + 1):
            if i == periods:
                amount = depreciable - per_period * (periods - 1)
            else:
                amount = per_period
            amount = self.currency_id.round(amount)
            accumulated_after_posted = self.currency_id.round(
                accumulated_after_posted + amount,
            )
            remaining = self.currency_id.round(
                self.acquisition_cost + self.revaluation_adjustment
                - accumulated_after_posted,
            )
            Line.create({
                'asset_id': self.id,
                'sequence': last_seq + i,
                'depreciation_date': period_date,
                'amount': amount,
                'accumulated': accumulated_after_posted,
                'remaining_value': remaining,
            })
            period_date = self._next_period_end(period_date)

    def _maybe_mark_fully_depreciated(self):
        self = self._eh_workflow_action()
        for asset in self:
            if asset.state != 'running':
                continue
            unposted = asset.depreciation_line_ids.filtered(
                lambda l: not l.is_posted,
            )
            if not unposted and asset.net_book_value <= asset.salvage_value:
                asset.state = 'fully_depreciated'

    def _eh_elapsed_month_ends(self, as_of):
        """Number of monthly periods elapsed under the module's month-end
        schedule convention: counts month-end dates from the in-service
        month end through as_of, inclusive only when as_of itself is a
        month end (a mid-month date has not completed its period)."""
        self.ensure_one()
        start = self._month_end(self.in_service_date)
        if as_of < start:
            return 0
        elapsed = (as_of.year - start.year) * 12 + (as_of.month - start.month)
        if as_of == self._month_end(as_of):
            elapsed += 1
        return elapsed

    # ---- cron ----

    @api.model
    def _cron_post_due(self, batch_size=200):
        today = fields.Date.context_today(self)
        domain = [
            ('state', '=', 'running'),
        ]
        assets = self.search(domain, limit=batch_size)

        # Per-asset savepoint via the shared batch mixin so one bad asset
        # does not poison the cursor and abort the rest of the batch.
        def _post_asset(asset):
            due = asset.depreciation_line_ids.filtered(
                lambda l: not l.is_posted
                and l.depreciation_date <= today,
            ).sorted('depreciation_date')
            for line in due:
                line.action_post()
            asset._maybe_mark_fully_depreciated()

        self._eh_for_each_savepoint(
            assets, _post_asset, log_label="Auto post",
        )

    # ---- record helpers ----

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for asset in self:
            if asset.code and asset.name and asset.name != asset.code:
                asset.display_name = "%s / %s" % (asset.code, asset.name)
            else:
                asset.display_name = asset.code or asset.name or '' 


    @api.constrains('acquisition_cost', 'state')
    def _check_acquisition_cost(self):
        for rec in self:
            if rec.state != 'draft' and rec.acquisition_cost <= 0:
                raise ValidationError(_(
                    'Acquisition cost must be positive once the asset '
                    'leaves the draft state.'
                ))