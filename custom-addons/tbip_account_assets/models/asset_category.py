# -*- encoding: utf-8 -*-
##############################################################################
#
# ERP Heritage
# Copyright (C) 2026 (https://www.erpheritage.com.au/)
#
##############################################################################
"""
Asset categories.

A category groups assets sharing the same default useful life, salvage
treatment, depreciation method and posting accounts. Asset records inherit
from a category at creation; values can be overridden per asset before the
schedule is generated.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.addons.tbip_account_base.tools.orm_compat import read_group_compat


class EhAssetCategory(models.Model):
    _name = 'asset.category'
    _description = "Fixed Asset Category"
    _parent_name = "parent_id"
    _parent_store = True
    _rec_name = 'complete_name'
    _order = 'complete_name'

    name = fields.Char(required=True)
    complete_name = fields.Char(
        string='Complete Name', compute='_compute_complete_name',
        recursive=True, store=True,
    )
    parent_id = fields.Many2one(
        'asset.category', string='Parent Category',
        index=True, ondelete='cascade',
    )
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many(
        'asset.category', 'parent_id', string='Child Categories',
    )
    child_count = fields.Integer(
        string='Sub-categories', compute='_compute_child_count',
    )
    classification_id = fields.Many2one(
        'asset.classification', string='Classification',
        help='Accounting classification for all assets in this category.',
    )
    classification_code = fields.Selection(
        related='classification_id.code', string='Classification Code',
    )
    code = fields.Char(
        help="Short internal code, e.g. ITHW for IT Hardware.",
    )
    active = fields.Boolean(default=True)
    post_journals = fields.Boolean(
        string="Post Journal Entries",
        default=False,
        help="When enabled, assets in this category post depreciation and "
             "related journal entries to the ledger. When disabled "
             "(cash-basis), schedules are computed as a memorandum record "
             "only and no journals are posted, and posting-account setup is "
             "not required to activate the asset.",
    )

    method = fields.Selection([
        ('straight_line', "Straight Line"),
        ('reducing_balance', "Reducing Balance"),
        ('units_of_production', "Units of Production"),
        ('manual', "Manual"),
    ], required=True, default='straight_line')

    useful_life_months = fields.Integer(
        string="Useful Life (months)", default=60,
        help="Default useful life used to seed assets in this category.",
    )
    salvage_rate = fields.Float(
        string="Salvage Rate (0-1)", default=0.0,
        help="Default salvage value as a fraction of acquisition cost.",
    )
    declining_factor = fields.Float(
        default=2.0,
        help="Multiplier on the straight line rate when method is "
             "reducing balance. 2.0 yields double declining balance.",
    )
    prorate_first_period = fields.Boolean(
        default=True,
        help="If set, the first period is prorated based on days in "
             "service. Otherwise the first period charges the full amount.",
    )
    prorata_mode = fields.Selection(
        [
            ('none', "Full first period"),
            ('daily', "By days in service"),
            ('half', "Half first period (mid-period convention)"),
        ],
        help="Default first-period proration mode seeded onto assets in "
             "this category. When blank, the Prorate First Period switch "
             "applies.",
    )

    asset_account_id = fields.Many2one(
        'account.account', string="Asset Account",
        domain="[('account_type', 'in', ['asset_fixed', 'asset_non_current', 'expense', 'expense_depreciation', 'expense_direct_cost'])]",
        help="Where the asset is capitalised on the balance sheet.",
    )
    wip_asset_account_id = fields.Many2one(
        'account.account', string="WIP / CIP Asset Account",
        domain="[('account_type', 'in', ['asset_fixed', 'asset_non_current'])]",
        help="Construction/Work-In-Progress account used to accumulate "
             "cost while an asset is under construction. On completion the "
             "value is transferred from here to the Asset Account.",
    )
    depreciation_account_id = fields.Many2one(
        'account.account', string="Depreciation Expense Account",
        domain="[('account_type', '=', 'expense_depreciation')]",
        help="P/L account that the depreciation charge is booked to.",
    )
    accumulated_depreciation_account_id = fields.Many2one(
        'account.account', string="Accumulated Depreciation Account",
        domain="[('account_type', 'in', ['asset_fixed', 'asset_non_current'])]",
        help="Contra asset account on the balance sheet.",
    )
    disposal_gain_account_id = fields.Many2one(
        'account.account', string="Disposal Gain Account",
        domain="[('account_type', '=', 'income_other')]",
    )
    disposal_loss_account_id = fields.Many2one(
        'account.account', string="Disposal Loss Account",
        domain="[('account_type', '=', 'expense')]",
    )
    journal_id = fields.Many2one(
        'account.journal', string="Depreciation Journal",
        domain="[('type', '=', 'general')]",
    )
    acquisition_counterpart_account_id = fields.Many2one(
        'account.account', string="Acquisition Counterpart Account",
        help="Credit account used for the acquisition capitalisation "
             "entry posted when an asset is activated (Dr Asset Account / "
             "Cr this account = acquisition cost).",
    )

    # ---- Revaluation default accounts (pulled onto revaluation records) ----
    revaluation_counterpart_account_id = fields.Many2one(
        'account.account', string="Revaluation Counterpart Account",
    )
    revaluation_reserve_account_id = fields.Many2one(
        'account.account', string="Revaluation Reserve Account",
    )
    revaluation_income_account_id = fields.Many2one(
        'account.account', string="Revaluation Income Account",
    )

    # ---- Asset code sequence ----
    sequence_id = fields.Many2one(
        'ir.sequence', string="Asset Code Sequence",
        help="Sequence used to auto-generate the Asset Code for assets "
             "created in this category (generated on save when the code "
             "is empty).",
    )

    company_id = fields.Many2one(
        'res.company', required=True,
        default=lambda self: self.env.company,
    )

    asset_count = fields.Integer(compute='_compute_asset_count')

    detail_type = fields.Selection([
        ('building', 'Building'),
        ('equipment', 'Equipment'),
        ('vehicle', 'Vehicle'),
        ('computer', 'Computer/Laptop'),
        ('land', 'Land'),
        ('heritage', 'Heritage Asset'),
        ('software_license', 'Software License'),
        ('spectrum_right', 'Spectrum & Frequency Right'),
    ], string='Asset Detail Type')

    _sql_constraints = [
        ('uniq_code_company', 'unique(code, company_id)', 'Category code must be unique per company.'),
        ('check_useful_life_positive', "CHECK (method = 'manual' OR useful_life_months > 0)", 'Useful life must be greater than zero.'),
        ('check_salvage_rate_range', 'CHECK (salvage_rate >= 0 AND salvage_rate < 1)', 'Salvage rate must be in [0, 1).'),
    ]

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name(self):
        for category in self:
            if category.parent_id:
                category.complete_name = '%s / %s' % (
                    category.parent_id.complete_name, category.name)
            else:
                category.complete_name = category.name

    # Fields a sub-category takes over from its parent category.
    _PARENT_DEFAULT_FIELDS = (
        'method', 'useful_life_months', 'salvage_rate', 'prorate_first_period',
    )

    @api.onchange('parent_id')
    def _onchange_parent_id_defaults(self):
        if not self.parent_id:
            return
        for fname in self._PARENT_DEFAULT_FIELDS:
            self[fname] = self.parent_id[fname]

    @api.model_create_multi
    def create(self, vals_list):
        # Same defaults for categories created outside the form (import, code)
        for vals in vals_list:
            if vals.get('parent_id'):
                parent = self.browse(vals['parent_id'])
                for fname in self._PARENT_DEFAULT_FIELDS:
                    if fname not in vals:
                        vals[fname] = parent[fname]
        return super().create(vals_list)
    
    def _compute_child_count(self):
        for category in self:
            category.child_count = len(category.child_ids)

    @api.constrains('parent_id')
    def _check_category_recursion(self):
        if self._has_cycle():
            raise ValidationError(_(
                "You cannot create recursive asset categories."))

    def action_view_children(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sub-categories'),
            'res_model': 'asset.category',
            'view_mode': 'list,form',
            'domain': [('parent_id', '=', self.id)],
            'context': {'default_parent_id': self.id},
        }

    @api.depends()
    def _compute_asset_count(self):
        Asset = self.env['asset.asset']
        counts = dict(read_group_compat(Asset, 
            [('category_id', 'in', self.ids)],
            ['category_id'],
            ['__count'],
        ))
        for category in self:
            category.asset_count = counts.get(category, 0)

    @api.constrains('declining_factor', 'method')
    def _check_declining_factor(self):
        for category in self:
            if category.method == 'reducing_balance' and category.declining_factor <= 0:
                raise ValidationError(_(
                    "Declining factor must be positive for reducing "
                    "balance method (category %s).", category.name,
                ))

    def action_view_assets(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Assets in %s", self.name),
            'res_model': 'asset.asset',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('category_id', '=', self.id)],
            'context': {'default_category_id': self.id},
        }