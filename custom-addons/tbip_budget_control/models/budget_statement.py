from collections import defaultdict
from odoo import api, fields, models, _
import json
from odoo.exceptions import ValidationError,UserError
from lxml import etree
from datetime import datetime
from dateutil.relativedelta import relativedelta



class BudgetStatement(models.Model):
    _name = 'budget.statement'
    _description = 'Budget Statement'
    _inherit = ["mail.thread", "mail.activity.mixin", 'auth.document.mixin']

    name = fields.Char(string='Reference', default='/', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('approved', 'Approved'),
        ],default='draft',string="Status")

    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True
    )

    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True,
    )

    # Central / Local totals computed from the statement lines.
    # Prepared  = SUM(line.fy_approved) grouped by line.segment1 expense-tier layer.
    # Proposed  = per distinct (preparation_l1_id, layer), the L1's proposed_ceiling_amount.
    total_prepared_central = fields.Monetary(
        string="Total Prepared Amount Central",
        compute='_compute_central_local_totals', store=False)
    total_prepared_local = fields.Monetary(
        string="Total Prepared Amount Local",
        compute='_compute_central_local_totals', store=False)
    total_proposed_central = fields.Monetary(
        string="Total Proposed Amount Central",
        compute='_compute_central_local_totals', store=False)
    total_proposed_local = fields.Monetary(
        string="Total Proposed Amount Local",
        compute='_compute_central_local_totals', store=False)
    deviation_central = fields.Monetary(
        string="Deviation Amount Central",
        compute='_compute_central_local_totals', store=False,
        help="Prepared - Proposed (Central), only when Proposed is less than "
             "Prepared; otherwise zero.")
    deviation_local = fields.Monetary(
        string="Deviation Amount Local",
        compute='_compute_central_local_totals', store=False,
        help="Prepared - Proposed (Local), only when Proposed is less than "
             "Prepared; otherwise zero.")

    # Guard / reference fields so each reserve JE is posted once, on approval.
    prepared_central_move_id = fields.Many2one(
        'account.move', string="Prepared JE Central", readonly=True, copy=False)
    prepared_local_move_id = fields.Many2one(
        'account.move', string="Prepared JE Local", readonly=True, copy=False)
    deviation_central_move_id = fields.Many2one(
        'account.move', string="Deviation JE Central", readonly=True, copy=False)
    deviation_local_move_id = fields.Many2one(
        'account.move', string="Deviation JE Local", readonly=True, copy=False)
    additional_reserve_move_id = fields.Many2one(
        'account.move', string="Additional Fund JE (Reserve)", readonly=True, copy=False)
    additional_govt_move_id = fields.Many2one(
        'account.move', string="Additional Fund JE (Govt)", readonly=True, copy=False)


    # Live fund balances (same In-Out formula as the Budget Fund screen),
    # resolved from the JE configuration accounts for this budget year.
    reserve_fund_balance = fields.Monetary(
        string="Reserve Fund Balance",
        compute='_compute_fund_balances', store=False)
    govt_reserve_fund_balance = fields.Monetary(
        string="Govt Priority Fund Balance",
        compute='_compute_fund_balances', store=False)

    additional_move_ids = fields.Many2many(
        'account.move',
        string="Additional Detail Journal Entries",
        compute='_compute_additional_move_ids',
    )
    additional_move_count = fields.Integer(
        compute='_compute_additional_move_ids',
    )

    revenue_line_ids = fields.One2many(
        'budget.statement.revenue.line',
        'statement_id',
        string="Revenue Statement"
    )

    # Non-EBF view of the revenue lines, used by the main "Revenue Statement"
    # tab on the State Budget Statement (where EBF revenue has its own tab).
    # Both fields share the same table; this one simply hides EBF revenue.
    non_ebf_revenue_line_ids = fields.One2many(
        'budget.statement.revenue.line',
        'statement_id',
        string="Revenue Statement",
        domain=[('budget_ceiling_type_id.type', 'in',
                 ('tax', 'non_tax', 'centrally_managed', 'technical_revenue'))],
    )

        # value_type -> list of (label, One2many field name) that must be fetched.
    # General Statement is intentionally excluded.
    _REQUIRED_TABS_BY_VALUE_TYPE = {
        'recurrent': [
            ('Revenue Statement', 'revenue_line_ids'),
            ('Recurrent Expenditure Statement', 'recurrent_expenditure_line_ids'),
        ],
        'state_recurrent': [
            ('Revenue Statement', 'revenue_line_ids'),
            ('Recurrent Expenditure Statement', 'recurrent_expenditure_line_ids'),
        ],
        'ebf': [
            ('Revenue Statement', 'revenue_line_ids'),
            ('Recurrent Expenditure Statement', 'recurrent_expenditure_line_ids'),
        ],
        'capital': [
            ('Capital Expenditure Statement', 'capital_expenditure_line_ids'),
        ],
        'state_capital': [
            ('Capital Expenditure Statement', 'capital_expenditure_line_ids'),
        ],
    }

        # Keyed by value_type (individual / existing statements).
    # NOTE: the Recurrent Expenditure tab binds to expenditure_line_ids for
    # all non-state statements (view line 175), so use that field here.
    _REQUIRED_TABS_BY_VALUE_TYPE = {
        'recurrent': [
            ('Revenue Statement', 'revenue_line_ids'),
            ('Recurrent Expenditure Statement', 'expenditure_line_ids'),
        ],
        'state_recurrent': [
            ('Revenue Statement', 'revenue_line_ids'),
            ('Recurrent Expenditure Statement', 'expenditure_line_ids'),
        ],
        'ebf': [
            ('Revenue Statement', 'revenue_line_ids'),
            ('Recurrent Expenditure Statement', 'expenditure_line_ids'),
        ],
        'capital': [
            ('Capital Expenditure Statement', 'expenditure_line_ids'),
        ],
        'state_capital': [
            ('Capital Expenditure Statement', 'expenditure_line_ids'),
        ],
    }

    # Full Generation of State Budget Statement (uses recurrent_expenditure_line_ids).
    _REQUIRED_TABS_STATE_BUDGET = [
        ('Revenue Statement', 'revenue_line_ids'),
        ('Recurrent Expenditure Statement', 'recurrent_expenditure_line_ids'),
        ('Capital Expenditure Statement', 'capital_expenditure_line_ids'),
        ('EBF Revenue Statement', 'extra_budgetary_fund_revenue_line_ids'),
        ('EBF Expenditure Statement', 'extra_budgetary_fund_line_ids'),
    ]

    # Consolidation - Recurrent and Capital (overall_consolidated).
    _REQUIRED_TABS_OVERALL_CONSOLIDATED = [
        ('Revenue Statement', 'revenue_line_ids'),
        ('Recurrent Expenditure Statement', 'expenditure_line_ids'),
    ]

    def _get_required_statement_tabs(self):
        """Return the list of (label, field) tabs that must be fetched.
        Two statements are driven by menu_category; the rest by value_type.
        General Statement is always excluded."""
        self.ensure_one()
        if self.menu_category == 'state_budget_statement':
            return self._REQUIRED_TABS_STATE_BUDGET
        if self.menu_category == 'overall_consolidated':
            return self._REQUIRED_TABS_OVERALL_CONSOLIDATED
        return self._REQUIRED_TABS_BY_VALUE_TYPE.get(self.value_type, [])

    def _check_statements_fetched(self):
        for rec in self:
            required = rec._get_required_statement_tabs()
            missing = [label for label, fname in required if not rec[fname]]
            if missing:
                raise ValidationError(_(
                    "Please fetch data for all statements before submitting "
                    "for approval.\nMissing: %s"
                ) % ", ".join(missing))

    def write(self, vals):
        new_state = vals.get('state')
        if new_state and new_state != 'draft':
            for rec in self:
                if rec.state == 'draft':
                    rec._check_statements_fetched()
        res = super().write(vals)
        if vals.get('state') == 'approved':
            self._post_deviation_journal_entries()
        return res

    @api.depends('additional_reserve_move_id', 'additional_govt_move_id')
    def _compute_additional_move_ids(self):
        for rec in self:
            moves = rec.additional_reserve_move_id | rec.additional_govt_move_id
            rec.additional_move_ids = moves
            rec.additional_move_count = len(moves)

    def action_view_additional_moves(self):
        self.ensure_one()
        moves = self.additional_move_ids
        action = {
            'name': _("Additional Detail Journal Entries"),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'domain': [('id', 'in', moves.ids)],
            'context': {'create': False},
        }
        if len(moves) == 1:
            action.update({'view_mode': 'form', 'res_id': moves.id})
        else:
            action.update({'view_mode': 'list,form'})
        return action

    def _fund_account_balance(self, account):
        """Balance of a fund account, computed exactly like budget.fund.line:
        In = |sum of negative analytic amounts|, Out = |sum of positive|,
        Balance = In - Out."""
        if not account:
            return 0.0
        lines = self.env['account.analytic.line'].sudo().search(
            [('general_account_id', '=', account.id)])
        positive = abs(sum(lines.filtered(lambda l: l.amount < 0).mapped('amount')))
        negative = abs(sum(lines.filtered(lambda l: l.amount > 0).mapped('amount')))
        return positive - negative

    @api.depends('menu_category', 'fiscal_year_id')
    def _compute_fund_balances(self):
        Config = self.env['budget.account.config'].sudo()
        for rec in self:
            rec.reserve_fund_balance = 0.0
            rec.govt_reserve_fund_balance = 0.0
            if rec.menu_category == 'state_recurrent_consolidated':
                line = Config._get_config_line(
                    rec.fiscal_year_id, 'reserve', rec.company_id)
                rec.reserve_fund_balance = rec._fund_account_balance(
                    line.debit_account_id if line else False)
            elif rec.menu_category == 'state_capital_consolidated':
                res_line = Config._get_config_line(
                    rec.fiscal_year_id, 'capital_reserve', rec.company_id)
                rec.reserve_fund_balance = rec._fund_account_balance(
                    res_line.debit_account_id if res_line else False)
                gov_line = Config._get_config_line(
                    rec.fiscal_year_id, 'govt_priority', rec.company_id)
                rec.govt_reserve_fund_balance = rec._fund_account_balance(
                    gov_line.debit_account_id if gov_line else False)

    @api.depends(
        'expenditure_line_ids.fy_approved', 'expenditure_line_ids.segment1',
        'expenditure_line_ids.preparation_l1_id',
        'expenditure_line_ids.budget_ceiling_type_id',
    )
    def _compute_central_local_totals(self):
        for rec in self:
            prepared = {'central': 0.0, 'local': 0.0}
            proposed = {'central': 0.0, 'local': 0.0}
            seen_proposed = set()  # (preparation_l1_id, layer) -> count once

            # Only the real expenditure lines shown on this statement's views:
            # recurrent / capital / centrally managed. Revenue types, technical
            # expenditure and EBF expenditure are excluded from the totals.
            included_types = (
                'recurrent_expenditure',
                'capital_expenditure',
                'centrally_managed_expenses',
            )
            for line in rec.expenditure_line_ids:
                if line.budget_ceiling_type_id.type not in included_types:
                    continue
                seg = line.segment1
                layer = seg.tier_type_id.layer if seg and seg.tier_type_id else False
                if layer not in ('central', 'local'):
                    continue

                # Prepared: sum fy_approved of every line in this layer
                prepared[layer] += line.fy_approved or 0.0

                # Proposed: the L1's proposed ceiling, counted once per (L1, layer)
                l1 = line.preparation_l1_id
                if l1:
                    key = (l1.id, layer)
                    if key not in seen_proposed:
                        seen_proposed.add(key)
                        proposed[layer] += l1.proposed_ceiling_amount or 0.0

            rec.total_prepared_central = prepared['central']
            rec.total_prepared_local = prepared['local']
            rec.total_proposed_central = proposed['central']
            rec.total_proposed_local = proposed['local']

            # Deviation only when Proposed < Prepared (shortfall); else zero.
            rec.deviation_central = max(
                prepared['central'] - proposed['central'], 0.0)
            rec.deviation_local = max(
                prepared['local'] - proposed['local'], 0.0)

    # menu_category -> (prepared fund_type, deviation fund_type) for the
    # on-approval reserve JEs. Each consolidation type uses its own config lines.
    _SUMMARY_JE_FUND_TYPES = {
        'state_recurrent_consolidated': ('recurrent_prepared', 'reserve',
                                         'Recurrent Consolidation'),
        'state_capital_consolidated': ('capital_prepared', 'capital_reserve',
                                       'Capital Consolidation'),
    }

    def _post_deviation_journal_entries(self):
        """On approval of a State Recurrent / State Capital Budget Consolidation,
        post JEs for the summary amounts:
          - Total Prepared Amount Central / Local -> the consolidation's
            'prepared' config line (its own accounts).
          - Deviation Amount Central / Local      -> the consolidation's
            'reserve' config line.
        Each amount posts its own entry, once, and only when strictly positive
        (0 or negative -> no entry)."""
        Move = self.env['account.move'].sudo()
        Config = self.env['budget.account.config'].sudo()
        # fund_type -> human label for error messages
        fund_labels = {
            'recurrent_prepared': _("Recurrent Prepared"),
            'reserve': _("Reserve"),
            'capital_prepared': _("Capital Prepared"),
            'capital_reserve': _("Capital Reserve"),
            'additional_from_reserve': _("Additional Fund from Reserve (Recurrent)"),
            'additional_from_capital_reserve': _("Additional Fund from Reserve (Capital)"),
            'additional_from_govt': _("Additional Fund from Govt"),
        }
        for rec in self:
            fund_types = self._SUMMARY_JE_FUND_TYPES.get(rec.menu_category)
            if not fund_types:
                continue
            prepared_ft, deviation_ft, doc_label = fund_types
            # (label, amount, guard move field, config fund_type to source accounts)
            sections = [
                ('Prepared Central', rec.total_prepared_central,
                 'prepared_central_move_id', prepared_ft),
                ('Prepared Local', rec.total_prepared_local,
                 'prepared_local_move_id', prepared_ft),
                ('Deviation Central', rec.deviation_central,
                 'deviation_central_move_id', deviation_ft),
                ('Deviation Local', rec.deviation_local,
                 'deviation_local_move_id', deviation_ft),
            ]
            # Additional Fund Granted: value = sum of the granted columns on the
            # Additional Details lines. Reserve for both consolidations; Govt
            # priority only for capital.
            granted_reserve = sum(
                rec.additional_details_ids.mapped('granted_from_reserve'))
            reserve_add_ft = (
                'additional_from_capital_reserve'
                if rec.menu_category == 'state_capital_consolidated'
                else 'additional_from_reserve')
            sections.append((
                'Additional From Reserve', granted_reserve,
                'additional_reserve_move_id', reserve_add_ft))

            if rec.menu_category == 'state_capital_consolidated':
                granted_govt = sum(
                    rec.additional_details_ids.mapped('granted_from_govt'))
                sections.append((
                    'Additional From Govt', granted_govt,
                    'additional_govt_move_id', 'additional_from_govt'))
            # Only post for amounts that are > 0 and not already posted.
            if not any((amount or 0.0) > 0.0 and not rec[mf]
                       for _l, amount, mf, _ft in sections):
                continue
            config_lines = {}  # cache per fund_type
            for label_part, amount, move_field, fund_type in sections:
                if rec[move_field] or (amount or 0.0) <= 0.0:
                    continue
                if fund_type not in config_lines:
                    config_lines[fund_type] = Config._get_config_line(
                        rec.fiscal_year_id, fund_type, rec.company_id)
                line = config_lines[fund_type]
                if line and not line.post_entry:
                    continue
                if not line:
                    raise ValidationError(_(
                        "No '%(ft)s' account configuration found for budget year "
                        "'%(fy)s'. Configure it under Budget > Configuration > "
                        "Budget Account Configuration before approving."
                    ) % {'ft': fund_labels.get(fund_type, fund_type),
                         'fy': rec.fiscal_year_id.display_name or ''})
                missing = []
                if not line.journal_id:
                    missing.append(_("Journal"))
                if not line.debit_account_id:
                    missing.append(_("Debit Account"))
                if not line.credit_account_id:
                    missing.append(_("Credit Account"))
                if missing:
                    raise ValidationError(_(
                        "%(ft)s journal configuration is incomplete for budget "
                        "year '%(fy)s'. Missing: %(fields)s."
                    ) % {'ft': fund_labels.get(fund_type, fund_type),
                         'fy': rec.fiscal_year_id.display_name or '',
                         'fields': ", ".join(missing)})
                je_label = _("%(doc)s %(part)s %(name)s") % {
                    'doc': doc_label, 'part': label_part, 'name': rec.name or ''}
                move = Move.create({
                    'move_type': 'entry',
                    'journal_id': line.journal_id.id,
                    'date': fields.Date.context_today(rec),
                    'ref': je_label,
                    'segment1': line.segment1.id or False,
                    'segment2': line.segment2.id or False,
                    'line_ids': [
                        (0, 0, {'name': je_label, 'account_id': line.debit_account_id.id,
                                'debit': amount, 'credit': 0.0}),
                        (0, 0, {'name': je_label, 'account_id': line.credit_account_id.id,
                                'debit': 0.0, 'credit': amount}),
                    ],
                })
                move.action_post()
                rec[move_field] = move.id
        return True

    def action_post_recurrent_jes(self):
        """Manual trigger (button) to post the recurrent-consolidation reserve
        JEs. Same logic as the on-approval hook."""
        self._post_deviation_journal_entries()
        return True



    # LINES
    revenue_line_ids = fields.One2many(
        'budget.statement.revenue.line',
        'statement_id',
        string="Revenue Statements"
    )

    expenditure_line_ids = fields.One2many(
        'budget.statement.expenditure.line',
        'statement_id',
        string="Expenditure Statement"
    )

    recurrent_expenditure_line_ids = fields.One2many(
        'budget.statement.expenditure.line',
        'statement_id',
        string="Recurrent Expenditure Lines",
        domain=[
            ('budget_ceiling_type_id.type', 'in', (
                'recurrent_expenditure',
                'centrally_managed_expenses',
                'technical_expenditure',
            )),
        ],
    )

    capital_expenditure_line_ids = fields.One2many(
        'budget.statement.expenditure.line',
        'statement_id',
        string="Capital Expenditure Lines",
        domain=[('budget_ceiling_type_id.type', '=', 'capital_expenditure')],
    )

    extra_budgetary_fund_line_ids = fields.One2many(
        'budget.statement.expenditure.line',
        'statement_id',
        string="Extra Budgetary Fund Lines",
        domain=[('budget_ceiling_type_id.type', '=', 'extra_budgetary_funds_expenditure')],
    )

    extra_budgetary_fund_revenue_line_ids = fields.One2many(
        'budget.statement.revenue.line',
        'statement_id',
        string="Extra Budgetary Fund Revenue Lines",
        domain=[('budget_ceiling_type_id.type', '=', 'extra_budgetary_funds_revenue')],
    )

    summary_line_ids = fields.One2many(
        'budget.state.budget.statement.summary.line',
        'statement_id',
        string="Summary Lines",
    )

    summary_line_count = fields.Integer(
        compute='_compute_summary_line_count',
    )

    active = fields.Boolean(string="Active", default=True)
    additional_details_ids = fields.One2many(
    'budget.statement.additional.details',
    'budget_statement_id',
    domain=[('year_type', '=', 'current')],
    string="Additional Details",
    )

    additional_details_ids = fields.One2many(
    'budget.statement.additional.details',
    'budget_statement_id',
    domain=[('year_type', '=', 'current')],
    string="Additional Details",
    )

    # has_selected_additional_details = fields.Boolean(
    #     compute="_compute_has_selected_additional_details"
    # )

    amount_labels_json = fields.Char(compute='_compute_amount_labels_json')

    _AMOUNT_COLS = [
        ["current_year_approved", "plus_1_approved", "plus_2_approved"],
        ["current_year_approved_final", "plus_1_approved_final", "plus_2_approved_final"],
    ]

    @api.depends('fiscal_year_id')
    def _compute_amount_labels_json(self):
        for rec in self:
            rec.amount_labels_json = json.dumps([
                {"label": "Requested Amount", "columns": self._AMOUNT_COLS[0]},
                {"label": "Approved Amount",  "columns": self._AMOUNT_COLS[1]},
            ])


    def action_fetch_additional_details_from_preparation(self):
        self.ensure_one()
        if not self.fiscal_year_id:
            raise UserError(_("Fiscal Year is required."))

        seg_fields = [f'segment{i}' for i in range(1, 11)]

        # Consolidation statements → pull ALL additional-detail rows for the fiscal year.
        consolidation_menus = (
            'state_recurrent_consolidated',
            'state_capital_consolidated',
            'overall_consolidated',
            'state_budget_statement',
        )
        is_consolidation = self.menu_category in consolidation_menus

        if is_consolidation:
            prep_domain = [
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('state', '=', 'approved'),
                ('active', '=', True),
            ]
            # Capital consolidation -> only Capital Expenditure preparations
            # (all organisations), so Additional Details come from every capital
            # statement line across orgs.
            if self.menu_category == 'state_capital_consolidated':
                prep_domain.append(
                    ('budget_ceiling_type_id.type', '=', 'capital_expenditure'))
            prep_ids = self.env['budget.preparation'].search(prep_domain).ids
            src_rows = self.env['additional.details'].search([
                ('budget_preparation_id', 'in', prep_ids),
                ('year_type', '=', 'current'),
            ])

        else:
            # Individual statements → require segment1 and route by tier/value_type.
            if not self.segment1:
                raise UserError(_("Organization is required."))

            recurrent_types = (
                'recurrent_expenditure',
                'centrally_managed_expenses',
                'technical_expenditure',
            )
            capital_types = ('capital_expenditure',)

            if self.value_type == 'recurrent':
                type_filter = recurrent_types
            elif self.value_type == 'capital':
                type_filter = capital_types
            else:
                raise UserError(_("Fetch is only supported on Recurrent or Capital statements."))

            use_two_path = (self.tier == 'tier2' and self.value_type == 'recurrent')

            preparations = self.env['budget.preparation'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('budget_ceiling_type_id.type', 'in', type_filter),
                ('state', '=', 'approved'),
                ('active', '=', True)
            ])

            src_rows = self.env['additional.details']
            for prep in preparations:
                base_domain = [
                    ('budget_preparation_id', '=', prep.id),
                    ('year_type', '=', 'current'),
                ]
                if prep.segment1 == self.segment1:
                    src_rows |= self.env['additional.details'].search(base_domain)
                elif use_two_path:
                    has_l2_match = self.env['budget.preparation.l2'].search_count([
                        ('budget_preparation_l1_id.preparation_id', '=', prep.id),
                        ('segment1', '=', self.segment1.id),
                    ])
                    if has_l2_match:
                        src_rows |= self.env['additional.details'].search(
                            base_domain + [('segment1', '=', self.segment1.id)]
                        )

        if not src_rows:
            raise UserError(_("No matching Additional Details found."))

        existing_keys = {
            (r.account_id.id, r.year_type) + tuple(r[f].id for f in seg_fields)
            for r in self.additional_details_ids
        }

        vals_list = []
        for src in src_rows:
            key = (src.account_id.id, src.year_type) + tuple(src[f].id for f in seg_fields)
            if key in existing_keys:
                continue
            existing_keys.add(key)
            vals_list.append({
                'budget_statement_id': self.id,
                'year_type': src.year_type,
                'account_id': src.account_id.id,
                **{f: src[f].id for f in seg_fields},
                'current_year_approved':       src.current_year_approved,
                'plus_1_approved':             src.plus_1_approved,
                'plus_2_approved':             src.plus_2_approved,
                'current_year_approved_final': src.current_year_approved_final,
                'plus_1_approved_final':       src.plus_1_approved_final,
                'plus_2_approved_final':       src.plus_2_approved_final,
            })

        if not vals_list:
            raise UserError(_("No new rows to fetch — all matching combinations already exist."))

        self.env['budget.statement.additional.details'].create(vals_list)
        return True

    @api.depends('summary_line_ids')
    def _compute_summary_line_count(self):
        for rec in self:
            rec.summary_line_count = len(rec.summary_line_ids)

    def action_open_summary_lines(self):
        self.ensure_one()
        self._sync_summary_lines()
        return {
            'type': 'ir.actions.act_window',
            'name': _('State Budget Statement Summary'),
            'res_model': 'budget.state.budget.statement.summary.line',
            'view_mode': 'list',
            'domain': [('statement_id', '=', self.id)],
            'context': {
                'default_statement_id': self.id,
                'active_statement_id': self.id,
            },
        }

    general_line_ids = fields.One2many(
        'budget.statement.general.line',
        'statement_id',
        string="General Statement"
    )

    general_content = fields.Html(string='Content', sanitize=False, translate=True)
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment1_domain = fields.Char(compute="_compute_segment1_domain")
    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string="Tier")

    value_type = fields.Selection([
        ('recurrent', 'Recurrent'),
        ('capital', 'Capital'),
        ('state_recurrent', 'State Recurrent'),
        ('state_capital', 'State Capital'),
        ('ebf', 'Extra Budgetary Funds'),
    ], string="Value Type")

    record_type = fields.Selection([
        ('individual', 'Individual'),
        ('consolidated', 'Consolidated'),
    ], string="Record Type")

    menu_category = fields.Selection([
        ('recurrent_consolidated', 'Recurrent Consolidated'),
        ('capital_consolidated', 'Capital Consolidated'),
        ('overall_consolidated', 'Overall Consolidated'),
        ('state_recurrent_consolidated', 'State Recurrent Consolidated'),
        ('state_capital_consolidated', 'State Capital Consolidated'),
        ('state_budget_statement', 'State Budget Statement'),
    ], string="Menu Category")



    # GROUP JSON
    revenue_groups_json = fields.Char(compute='_compute_groups_json')
    expenditure_groups_json = fields.Char(compute='_compute_groups_json')
    general_groups_json = fields.Char(compute='_compute_groups_json')


    _REV_COLS = [
        ["fy_minus_2_approved", "fy_minus_2_actual"],
        ["fy_minus_1_approved"],
        ["fy_approved"],
        ["fy_plus_1_approved"],
        ["fy_plus_2_approved"],
    ]

    _EXP_COLS = _REV_COLS
    _GEN_COLS = _REV_COLS

    additional_details_row_col_count = fields.Integer(
        compute='_compute_additional_details_row_col_count'
    )

    @api.depends('fiscal_year_id')
    def _compute_additional_details_row_col_count(self):
        allowed = self.env.company.allowed_analytic_plan_ids
        visible = 0
        for i in range(1, 11):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', f'segment{i}')], limit=1)
            if plan and plan in allowed:
                visible += 1
        for rec in self:
            rec.additional_details_row_col_count = visible + 1





    @api.depends('fiscal_year_id')
    def _compute_groups_json(self):
        for rec in self:

            year = (
                rec.fiscal_year_id.date_from.year
                if rec.fiscal_year_id and rec.fiscal_year_id.date_from
                else False
            )

            labels = (
                [
                    str(year - 2),
                    str(year - 1),
                    str(year),
                    str(year + 1),
                    str(year + 2),
                ]
                if year else
                ["FY-2", "FY-1", "FY", "FY+1", "FY+2"]
            )

            groups = [
                {"label": label, "columns": cols}
                for label, cols in zip(labels, rec._REV_COLS)
            ]

            rec.revenue_groups_json = json.dumps(groups)
            rec.expenditure_groups_json = json.dumps(groups)
            rec.general_groups_json = json.dumps(groups)


    @api.depends('tier')
    def _compute_segment1_domain(self):
        allowed_ids = self.env.user.allowed_segment1_ids.ids
        for rec in self:
            domain = [
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
            ]
            if allowed_ids:
                domain.append(('id', 'child_of', allowed_ids))
            if rec.tier == 'tier1':
                domain.append(('tier_type_id.tier', '=', '1'))
            elif rec.tier == 'tier2':
                domain.append(('tier_type_id.tier', '=', '2'))
            rec.segment1_domain = json.dumps(domain)



    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code('budget.statement') or '/'
        return super().create(vals_list)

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
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")

                if not field_name or not field_name.startswith("segment"):
                    continue

                # True if this field sits inside an embedded One2many <list>
                is_list_level = bool(node.xpath("ancestor::list"))

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    # Hide: column_invisible for list cells, invisible for form fields
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    if is_list_level:
                        node.set("column_invisible", "1")
                        modifiers['column_invisible'] = True
                    else:
                        node.set("invisible", "1")
                        modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set("string", plan.name or field_name.capitalize())

                # Preserve main-form segment1's computed segment1_domain (tier-based).
                # Remove this guard if you want the user+plan domain to apply there too.
                if field_name == 'segment1' and not is_list_level:
                    continue

                # ── allowed-segment + plan domain ──
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids

                restrict = f"('id','child_of',{allowed_ids})," if allowed_ids else ""
                node.set(
                    "domain",
                    f"[{restrict}('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]"
                )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res



    def fetch_revenue_lines(self):
        self.ensure_one()
        self.revenue_line_ids.unlink()

        if self.value_type == 'ebf':
            order = ['extra_budgetary_funds_revenue']
        else:
            order = ['tax', 'non_tax', 'centrally_managed', 'technical_revenue']

        PLANNING_CATEGORY_BY_CEILING = {
            'technical_revenue': 'technical_budget',
            'technical_expenditure': 'technical_budget',
            'extra_budgetary_funds_revenue': 'extra_budgetary_funds',
        }

        BudgetPreparation = self.env['budget.preparation']
        BudgetPlanning = self.env['budget.planning']
        RevenueLine = self.env['budget.statement.revenue.line']

        current_fy = self.fiscal_year_id
        segment1 = self.segment1

        allowed_org_ids = self.env['account.analytic.account'].search(
            [('id', 'child_of', segment1.id)]
        ).ids if segment1 else None

        for type_code in order:
            ceiling_type = self.env['budget.ceiling.type'].search(
                [('type', '=', type_code)], limit=1)
            if not ceiling_type:
                continue

            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type
            is_planning = ceiling_type_code in PLANNING_CATEGORY_BY_CEILING

            line_vals = []

            if not current_fy:
                created_any = False
            # =====================================================
            # NON-PLANNING -> budget.preparation (current FY only)
            # =====================================================
            elif not is_planning:
                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', current_fy.id),
                ], limit=1)
                self._check_sources_approved(preparation)
                for line in preparation.preparation_l1_ids:
                    for val in line.budget_preparation_l2_current_ids.with_context(
                        show_parent_account=True
                    ).filtered(
                        lambda r: (
                            r.segment1
                            and r.account_id
                            and r.account_id.account_chapter_id
                            and r.account_id.account_chapter_id.chapter_type == 'income'
                            and (allowed_org_ids is None
                                 or r.segment1.id in allowed_org_ids)
                        )
                    ):
                        line_vals.append({
                            'statement_id': self.id,
                            'budget_ceiling_type_id': ceiling_type_id,
                            'segment1': val.segment1.id,
                            'segment2': val.segment2.id,
                            'segment3': val.segment3.id,
                            'segment4': val.segment4.id,
                            'segment5': val.segment5.id,
                            'segment6': val.segment6.id,
                            'segment7': val.segment7.id,
                            'segment8': val.segment8.id,
                            'segment9': val.segment9.id,
                            'segment10': val.segment10.id,
                            'preparation_l1_id': line.id,
                            'account_id': val.account_id.id,
                            'fy_minus_2_approved': val.y_minus_2_approved or 0.0,
                            'fy_minus_2_actual':   val.y_minus_2_actual or 0.0,
                            'fy_minus_1_approved': val.y_minus_1_approved or 0.0,
                            'fy_approved':         val.current_year_approved or 0.0,
                            'fy_plus_1_approved':  val.plus_1_approved or 0.0,
                            'fy_plus_2_approved':  val.plus_2_approved or 0.0,
                        })

            # =====================================================
            # PLANNING (technical / EBF) -> budget.planning (no actual)
            # =====================================================
            else:
                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]
                planning_records = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', current_fy.id),
                ])
                self._check_sources_approved(planning_records)
                for planning in planning_records:
                    for planning_line in planning.planning_line_ids:
                        if ceiling_type_id not in \
                                planning_line.budget_type_id.budget_ceiling_type_ids.ids:
                            continue

                        details = planning_line.detail_line_ids.with_context(
                            show_parent_account=True
                        ).sudo().filtered(
                            lambda r: (
                                r.segment1
                                and r.account_id
                                and r.account_id.account_chapter_id
                                and r.account_id.account_chapter_id.chapter_type == 'income'
                                and (allowed_org_ids is None
                                     or r.segment1.id in allowed_org_ids)
                            )
                        )
                        for detail in details:
                            line_vals.append({
                                'statement_id': self.id,
                                'budget_ceiling_type_id': ceiling_type_id,
                                'segment1': detail.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,
                                'account_id': detail.account_id.id,
                                'fy_minus_2_approved': detail.amt_minus_2 or 0.0,
                                'fy_minus_2_actual':   0.0,
                                'fy_minus_1_approved': detail.amt_minus_1 or 0.0,
                                'fy_approved':         detail.amt_current or 0.0,
                                'fy_plus_1_approved':  detail.amt_plus_1 or 0.0,
                                'fy_plus_2_approved':  detail.amt_plus_2 or 0.0,
                            })

            if line_vals:
                RevenueLine.create(line_vals)

        if self.menu_category == 'state_budget_statement':
            self._sync_summary_lines()



    def fetch_consolidated_revenue_lines(self):
        self.ensure_one()

        if self.record_type != 'consolidated':
            raise UserError(_('This action only works for consolidated records.'))

        value_types = []
        menu_categories = []
        record_type = 'individual'

        if self.menu_category == 'recurrent_consolidated':
            value_types = ['recurrent']
        elif self.menu_category == 'capital_consolidated':
            value_types = ['capital']
        elif self.menu_category == 'overall_consolidated':
            value_types = ['state_recurrent', 'state_capital']
            menu_categories = [
                'state_recurrent_consolidated',
                'state_capital_consolidated'
            ]
            record_type = 'consolidated'
        elif self.menu_category == 'state_budget_statement':
            value_types = ['state_recurrent', 'state_capital']
            record_type = False

        Statement = self.env['budget.statement']
        RevenueLine = self.env['budget.statement.revenue.line']

        current_fy = self.fiscal_year_id
        segment1 = self.segment1

        if not current_fy:
            return True

        domain = [
            ('id', '!=', self.id),
            ('fiscal_year_id', '=', current_fy.id),
        ]

        if record_type:
            domain.append(('record_type', '=', record_type))

        if self.menu_category not in ('overall_consolidated', 'state_budget_statement'):
            domain.extend([
                ('tier', 'in', ['tier1', 'tier2']),
                ('segment1', 'child_of', segment1.id),
            ])

        if value_types:
            domain.append(('value_type', 'in', value_types))

        if menu_categories:
            domain.append(('menu_category', 'in', menu_categories))

        sources = Statement.search(domain)
        self._check_sources_approved(sources)

        # Remove existing revenue lines
        # self.revenue_line_ids.unlink()
        self.non_ebf_revenue_line_ids.unlink()

        # Fetch all matching source revenue lines
        source_lines = RevenueLine.search([
            ('statement_id', 'in', sources.ids),
            ('segment1', '!=', False),
            ('account_id', '!=', False),
            ('budget_ceiling_type_id.type', 'in', ('tax', 'non_tax', 'centrally_managed', 'technical_revenue')),
        ])

        SEG_FIELDS = tuple('segment%d' % i for i in range(1, 11))
        AMOUNT_FIELDS = (
            'fy_minus_2_approved', 'fy_minus_2_actual', 'fy_minus_1_approved',
            'fy_approved', 'fy_plus_1_approved', 'fy_plus_2_approved',
        )
        # One consolidated row per (ceiling type + segment1-10 + account). Each
        # (org, account) belongs to a single source statement, so the same key
        # arriving more than once is a duplicate carrying the SAME figure. Keep
        # one copy (de-duplicate) instead of one row per source line -- summing
        # here would double-count overlaps/duplicated source statements.
        deduped = {}
        for sline in source_lines:
            key = (sline.budget_ceiling_type_id.id, sline.account_id.id) \
                + tuple(sline[f].id for f in SEG_FIELDS)
            if key in deduped:
                continue
            vals = {
                'statement_id': self.id,
                'budget_ceiling_type_id': sline.budget_ceiling_type_id.id,
                'account_id': sline.account_id.id,
            }
            for f in SEG_FIELDS:
                vals[f] = sline[f].id
            for f in AMOUNT_FIELDS:
                vals[f] = sline[f] or 0.0
            deduped[key] = vals

        if deduped:
            RevenueLine.create(list(deduped.values()))

        return True



    def fetch_state_consolidated_revenue_lines(self):
        self.ensure_one()

        if self.record_type != 'consolidated':
            raise UserError(_('This action only works for consolidated records.'))

        Statement = self.env['budget.statement']
        RevenueLine = self.env['budget.statement.revenue.line']

        current_fy = self.fiscal_year_id

        if not current_fy:
            return True

        domain = [
            ('id', '!=', self.id),
            ('fiscal_year_id', '=', current_fy.id),
        ]

        if self.menu_category == 'state_recurrent_consolidated':
            domain += [
                ('record_type', '=', 'consolidated'),
                ('menu_category', '=', 'recurrent_consolidated'),
            ]
        elif self.menu_category == 'state_capital_consolidated':
            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'capital'),
                ('tier', '=', 'tier1'),
            ]

        sources = Statement.search(domain)
        self._check_sources_approved(sources)

        # Remove existing revenue lines
        # self.revenue_line_ids.unlink()
        self.non_ebf_revenue_line_ids.unlink()

        # Fetch all matching source revenue lines
        source_lines = RevenueLine.search([
            ('statement_id', 'in', sources.ids),
            ('segment1', '!=', False),
            ('account_id', '!=', False),
            ('budget_ceiling_type_id.type', 'in', ('tax', 'non_tax', 'centrally_managed', 'technical_revenue')),

        ])

        SEG_FIELDS = tuple('segment%d' % i for i in range(1, 11))
        AMOUNT_FIELDS = (
            'fy_minus_2_approved', 'fy_minus_2_actual', 'fy_minus_1_approved',
            'fy_approved', 'fy_plus_1_approved', 'fy_plus_2_approved',
        )
        # One consolidated row per (ceiling type + segment1-10 + account). The
        # source statements are per-organization consolidations that can overlap
        # or be duplicated, so the same key may arrive many times carrying the
        # SAME figure. Keep a single copy (de-duplicate) instead of creating one
        # row per source line -- summing here would double-count the overlaps.
        deduped = {}
        for sline in source_lines:
            key = (sline.budget_ceiling_type_id.id, sline.account_id.id) \
                + tuple(sline[f].id for f in SEG_FIELDS)
            if key in deduped:
                continue
            vals = {
                'statement_id': self.id,
                'budget_ceiling_type_id': sline.budget_ceiling_type_id.id,
                'account_id': sline.account_id.id,
            }
            for f in SEG_FIELDS:
                vals[f] = sline[f].id
            for f in AMOUNT_FIELDS:
                vals[f] = sline[f] or 0.0
            deduped[key] = vals

        if deduped:
            RevenueLine.create(list(deduped.values()))

        return True

    def fetch_expenditure_lines(self, type_filter=None):
        self.ensure_one()

        if self.value_type == 'recurrent':
            order = ['recurrent_expenditure', 'centrally_managed_expenses', 'technical_expenditure']
        elif self.value_type == 'capital':
            order = ['capital_expenditure']
        elif self.value_type == 'state_recurrent':
            order = ['recurrent_expenditure', 'centrally_managed_expenses', 'technical_expenditure']
        elif self.value_type == 'state_capital':
            order = ['capital_expenditure']
        elif self.value_type == 'ebf':
            order = ['extra_budgetary_funds_expenditure']
        elif self.menu_category == 'state_budget_statement':
            order = ['recurrent_expenditure', 'capital_expenditure',
                     'centrally_managed_expenses', 'technical_expenditure', 'extra_budgetary_funds_revenue','extra_budgetary_funds_revenue','extra_budgetary_funds_expenditure']
        else:
            order = ['recurrent_expenditure', 'capital_expenditure',
                     'centrally_managed_expenses', 'technical_expenditure']

        if type_filter:
            order = [t for t in order if t in type_filter]
            self.expenditure_line_ids.filtered(
                lambda l: l.budget_ceiling_type_id.type in type_filter
            ).unlink()
        else:
            self.expenditure_line_ids.unlink()

        PLANNING_CATEGORY_BY_CEILING = {
            'technical_revenue': 'technical_budget',
            'technical_expenditure': 'technical_budget',
            'extra_budgetary_funds_expenditure': 'extra_budgetary_funds',
        }

        BudgetPreparation = self.env['budget.preparation']
        BudgetPlanning = self.env['budget.planning']
        ExpenditureLine = self.env['budget.statement.expenditure.line']

        current_fy = self.fiscal_year_id
        segment1 = self.segment1

        # Organizations allowed on this statement's lines: the statement's own
        # organization (segment1) plus all of its child organizations. Sibling
        # or unrelated organizations (e.g. Tax Department on a National Treasury
        # statement) must never appear. None => no org scoping (e.g. State
        # Budget Statement, which has no segment1 and fetches every org).
        allowed_org_ids = self.env['account.analytic.account'].search(
            [('id', 'child_of', segment1.id)]
        ).ids if segment1 else None

        for type_code in order:
            ceiling_type = self.env['budget.ceiling.type'].search(
                [('type', '=', type_code)], limit=1)
            if not ceiling_type:
                continue

            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type
            is_planning = ceiling_type_code in PLANNING_CATEGORY_BY_CEILING

            line_vals = []

            if not current_fy:
                pass
            # =====================================================
            # NON-PLANNING -> budget.preparation (has actual)
            # =====================================================
            elif not is_planning:
                prep_domain = [
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('fiscal_year_id', '=', current_fy.id),
                ]
                # State Budget Statement has no segment1 -> fetch ALL records
                # irrespective of segment. Individual statements still scope
                # to their own segment1.
                if segment1:
                    prep_domain.append(('segment1', '=', segment1.id))
                preparations = BudgetPreparation.search(prep_domain)
                self._check_sources_approved(preparations)
                for preparation in preparations:
                  for line in preparation.preparation_l1_ids:
                    for val in line.budget_preparation_l2_current_ids.with_context(
                        show_parent_account=True
                    ).filtered(
                        lambda r: (
                            r.segment1
                            and r.account_id
                            and r.account_id.account_chapter_id
                            and r.account_id.account_chapter_id.chapter_type == 'expense'
                            and (allowed_org_ids is None
                                 or r.segment1.id in allowed_org_ids)
                        )
                    ):
                        line_vals.append({
                            'statement_id': self.id,
                            'budget_ceiling_type_id': ceiling_type_id,
                            'segment1': val.segment1.id,
                            'segment2': val.segment2.id,
                            'segment3': val.segment3.id,
                            'segment4': val.segment4.id,
                            'segment5': val.segment5.id,
                            'segment6': val.segment6.id,
                            'segment7': val.segment7.id,
                            'segment8': val.segment8.id,
                            'segment9': val.segment9.id,
                            'segment10': val.segment10.id,
                            'preparation_l1_id': line.id,
                            'account_id': val.account_id.id,
                            'fy_minus_2_approved': val.y_minus_2_approved or 0.0,
                            'fy_minus_2_actual':   val.y_minus_2_actual or 0.0,
                            'fy_minus_1_approved': val.y_minus_1_approved or 0.0,
                            'fy_approved':         val.current_year_approved or 0.0,
                            'fy_plus_1_approved':  val.plus_1_approved or 0.0,
                            'fy_plus_2_approved':  val.plus_2_approved or 0.0,
                        })

            # =====================================================
            # PLANNING (technical / EBF) -> budget.planning (no actual)
            # =====================================================
            else:
                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]
                planning_records = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', current_fy.id),
                ])
                self._check_sources_approved(planning_records)
                for planning in planning_records:
                    for planning_line in planning.planning_line_ids:
                        if ceiling_type_id not in \
                                planning_line.budget_type_id.budget_ceiling_type_ids.ids:
                            continue

                        details = planning_line.detail_line_ids.with_context(
                            show_parent_account=True
                        ).sudo().filtered(
                            lambda r: (
                                r.segment1
                                and r.account_id
                                and r.account_id.account_chapter_id
                                and r.account_id.account_chapter_id.chapter_type == 'expense'
                                and (allowed_org_ids is None
                                     or r.segment1.id in allowed_org_ids)
                            )
                        )

                        for detail in details:
                            line_vals.append({
                                'statement_id': self.id,
                                'budget_ceiling_type_id': ceiling_type_id,
                                'segment1': detail.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,
                                'account_id': detail.account_id.id,
                                'fy_minus_2_approved': detail.amt_minus_2 or 0.0,
                                'fy_minus_2_actual':   0.0,
                                'fy_minus_1_approved': detail.amt_minus_1 or 0.0,
                                'fy_approved':         detail.amt_current or 0.0,
                                'fy_plus_1_approved':  detail.amt_plus_1 or 0.0,
                                'fy_plus_2_approved':  detail.amt_plus_2 or 0.0,
                            })

            if line_vals:
                ExpenditureLine.create(line_vals)

        if self.menu_category == 'state_budget_statement':
            self._sync_summary_lines()

    def fetch_recurrent_expenditure_lines(self):
        return self.fetch_expenditure_lines(type_filter=[
            'recurrent_expenditure',
            'centrally_managed_expenses',
            'technical_expenditure',
        ])

    def fetch_capital_expenditure_lines(self):
        return self.fetch_expenditure_lines(type_filter=['capital_expenditure'])

    def fetch_extra_budgetary_fund_revenue_lines(self):
        self.ensure_one()

        Statement = self.env['budget.statement']
        RevenueLine = self.env['budget.statement.revenue.line']

        if not self.fiscal_year_id:
            return True

        source_statement = Statement.search([
            ('id', '!=', self.id),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('record_type', '=', 'individual'),
            ('value_type', '=', 'ebf'),
        ])
        self._check_sources_approved(source_statement)
        self.extra_budgetary_fund_revenue_line_ids.unlink()

        revenue_lines = RevenueLine.search([
            ('statement_id', 'in', source_statement.ids),
            ('budget_ceiling_type_id.type', '=', 'extra_budgetary_funds_revenue'),
        ])

        RevenueLine.create([
            {
                'statement_id': self.id,
                'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.account_id.id,
                'fy_minus_2_approved': line.fy_minus_2_approved,
                'fy_minus_2_actual': line.fy_minus_2_actual,
                'fy_minus_1_approved': line.fy_minus_1_approved,
                'fy_approved': line.fy_approved,
                'fy_plus_1_approved': line.fy_plus_1_approved,
                'fy_plus_2_approved': line.fy_plus_2_approved,
            }
            for line in revenue_lines
        ])

        return True


    def fetch_extra_budgetary_fund_expenditure_lines(self):
        self.ensure_one()

        Statement = self.env['budget.statement']
        ExpenditureLine = self.env['budget.statement.expenditure.line']

        if not self.fiscal_year_id:
            return True

        source_statement = Statement.search([
            ('id', '!=', self.id),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('record_type', '=', 'individual'),
            ('value_type', '=', 'ebf'),
        ])
        self._check_sources_approved(source_statement)
        self.extra_budgetary_fund_line_ids.unlink()

        expenditure_lines = ExpenditureLine.search([
            ('statement_id', 'in', source_statement.ids),
            ('budget_ceiling_type_id.type', '=', 'extra_budgetary_funds_expenditure'),
        ])

        ExpenditureLine.create([
            {
                'statement_id': self.id,
                'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.account_id.id,
                'fy_minus_2_approved': line.fy_minus_2_approved,
                'fy_minus_2_actual': line.fy_minus_2_actual,
                'fy_minus_1_approved': line.fy_minus_1_approved,
                'fy_approved': line.fy_approved,
                'fy_plus_1_approved': line.fy_plus_1_approved,
                'fy_plus_2_approved': line.fy_plus_2_approved,
            }
            for line in expenditure_lines
        ])

        return True



    def fetch_consolidated_expenditure_lines(self):
        self.ensure_one()

        if self.record_type != 'consolidated':
            raise UserError(_('This action only works for consolidated records.'))

        value_types = []
        menu_categories = []
        record_type = 'individual'

        if self.menu_category == 'recurrent_consolidated':
            value_types = ['recurrent']
        elif self.menu_category == 'capital_consolidated':
            value_types = ['capital']
        elif self.menu_category == 'overall_consolidated':
            value_types = ['state_recurrent', 'state_capital']
            menu_categories = ['state_recurrent_consolidated', 'state_capital_consolidated']
            record_type = 'consolidated'
        elif self.menu_category == 'state_budget_statement':
            value_types = ['state_recurrent', 'state_capital', 'ebf']
            record_type = False

        Statement = self.env['budget.statement']
        ExpenditureLine = self.env['budget.statement.expenditure.line']

        current_fy = self.fiscal_year_id
        segment1 = self.segment1

        # Clear existing lines before refetching
        self.expenditure_line_ids.unlink()

        if not current_fy:
            return True

        domain = [
            ('id', '!=', self.id),
            ('fiscal_year_id', '=', current_fy.id),
        ]
        if record_type:
            domain.append(('record_type', '=', record_type))
        if self.menu_category not in ('overall_consolidated', 'state_budget_statement'):
            domain.extend([
                ('tier', 'in', ['tier1', 'tier2']),
                ('segment1', 'child_of', segment1.id),
            ])
        if value_types:
            domain.append(('value_type', 'in', value_types))
        if menu_categories:
            domain.append(('menu_category', 'in', menu_categories))

        sources = Statement.search(domain)
        self._check_sources_approved(sources)
        # Derive lines/ceiling types from the SOURCE records, not the consolidated record
        source_lines = ExpenditureLine.search([
            ('statement_id', 'in', sources.ids),
            ('segment1', '!=', False),
            ('account_id', '!=', False),
        ])

        SEG_FIELDS = tuple('segment%d' % i for i in range(1, 11))
        AMOUNT_FIELDS = (
            'fy_minus_2_approved', 'fy_minus_2_actual', 'fy_minus_1_approved',
            'fy_approved', 'fy_plus_1_approved', 'fy_plus_2_approved',
        )
        # One consolidated row per (ceiling type + segment1-10 + account). Each
        # (org, account) belongs to a single source statement, so the same key
        # arriving more than once is a duplicate carrying the SAME figure. Keep
        # one copy (de-duplicate) instead of one row per source line -- summing
        # here would double-count overlaps/duplicated source statements.
        deduped = {}
        for sline in source_lines:
            key = (sline.budget_ceiling_type_id.id, sline.account_id.id) \
                + tuple(sline[f].id for f in SEG_FIELDS)
            if key in deduped:
                continue
            vals = {
                'statement_id': self.id,
                'budget_ceiling_type_id': sline.budget_ceiling_type_id.id,
                'account_id': sline.account_id.id,
            }
            for f in SEG_FIELDS:
                vals[f] = sline[f].id
            for f in AMOUNT_FIELDS:
                vals[f] = sline[f] or 0.0
            deduped[key] = vals

        if deduped:
            ExpenditureLine.create(list(deduped.values()))

        return True



    def fetch_state_consolidated_expenditure_lines(self):
        self.ensure_one()

        if self.record_type != 'consolidated':
            raise UserError(_('This action only works for consolidated records.'))

        Statement = self.env['budget.statement']
        ExpenditureLine = self.env['budget.statement.expenditure.line']

        current_fy = self.fiscal_year_id

        # Clear existing lines before refetching
        self.expenditure_line_ids.unlink()

        if not current_fy:
            return True

        domain = [
            ('id', '!=', self.id),
            ('fiscal_year_id', '=', current_fy.id),
        ]
        if self.menu_category == 'state_recurrent_consolidated':
            domain += [
                ('record_type', '=', 'consolidated'),
                ('menu_category', '=', 'recurrent_consolidated'),
            ]
        elif self.menu_category == 'state_capital_consolidated':
            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'capital'),
                ('tier', '=', 'tier1'),
            ]

        sources = Statement.search(domain)
        self._check_sources_approved(sources)
        # Derive lines/ceiling types from the SOURCE records, not the consolidated record
        source_lines = ExpenditureLine.search([
            ('statement_id', 'in', sources.ids),
            ('segment1', '!=', False),
            ('account_id', '!=', False),
        ])

        for sline in source_lines:
            ExpenditureLine.create({
                'statement_id': self.id,
                'budget_ceiling_type_id': sline.budget_ceiling_type_id.id,
                'segment1': sline.segment1.id,
                'segment2': sline.segment2.id,
                'segment3': sline.segment3.id,
                'segment4': sline.segment4.id,
                'segment5': sline.segment5.id,
                'segment6': sline.segment6.id,
                'segment7': sline.segment7.id,
                'segment8': sline.segment8.id,
                'segment9': sline.segment9.id,
                'segment10': sline.segment10.id,
                'account_id': sline.account_id.id,
                'fy_minus_2_approved': sline.fy_minus_2_approved or 0.0,
                'fy_minus_2_actual':   sline.fy_minus_2_actual or 0.0,
                'fy_minus_1_approved': sline.fy_minus_1_approved or 0.0,
                'fy_approved':         sline.fy_approved or 0.0,
                'fy_plus_1_approved':  sline.fy_plus_1_approved or 0.0,
                'fy_plus_2_approved':  sline.fy_plus_2_approved or 0.0,
            })

        if self.menu_category == 'state_budget_statement':
            self._sync_summary_lines()

        return True


    def action_sync_summary_lines(self):
        """Rebuild summary_line_ids by aggregating the revenue + expenditure
        detail tables grouped by (ceiling_type, segments 1-10, account).

        Uses raw SQL for performance: one DELETE plus two INSERT...SELECT
        statements that pivot year_type into year columns via SUM(CASE WHEN).
        """
        for statement in self:
            statement._sync_summary_lines()
        return True

    def _sync_summary_lines(self):
        self.ensure_one()
        cr = self.env.cr

        # Wipe existing summary rows for this statement.
        cr.execute(
            "DELETE FROM budget_state_budget_statement_summary_line "
            "WHERE statement_id = %s",
            (self.id,),
        )

        # Aggregate directly from the LINE tables (fetch_* populates the flat
        # fy_*_approved columns on the lines, not the detail children).
        group_cols = (
            "l.budget_ceiling_type_id, "
            "l.segment1, l.segment2, l.segment3, l.segment4, l.segment5, "
            "l.segment6, l.segment7, l.segment8, l.segment9, l.segment10, "
            "l.account_id"
        )
        amount_cols = (
            "COALESCE(SUM(l.fy_minus_2_approved), 0) AS fy_minus_2_approved, "
            "COALESCE(SUM(l.fy_minus_1_approved), 0) AS fy_minus_1_approved, "
            "COALESCE(SUM(l.fy_approved), 0) AS fy_approved, "
            "COALESCE(SUM(l.fy_plus_1_approved), 0) AS fy_plus_1_approved, "
            "COALESCE(SUM(l.fy_plus_2_approved), 0) AS fy_plus_2_approved"
        )
        insert_cols = (
            "INSERT INTO budget_state_budget_statement_summary_line ("
            "statement_id, budget_ceiling_type_id, "
            "segment1, segment2, segment3, segment4, segment5, "
            "segment6, segment7, segment8, segment9, segment10, "
            "account_id, "
            "fy_minus_2_approved, fy_minus_1_approved, fy_approved, "
            "fy_plus_1_approved, fy_plus_2_approved, "
            "create_uid, create_date, write_uid, write_date)"
        )
        ts_cols = "%s, NOW() AT TIME ZONE 'UTC', %s, NOW() AT TIME ZONE 'UTC'"

        for line_table in (
            "budget_statement_revenue_line",
            "budget_statement_expenditure_line",
        ):
            cr.execute(
                f"{insert_cols} "
                f"SELECT %s, {group_cols}, {amount_cols}, {ts_cols} "
                f"FROM {line_table} l "
                f"WHERE l.statement_id = %s "
                f"GROUP BY {group_cols}",
                (self.id, self.env.uid, self.env.uid, self.id),
            )

        self.env['budget.state.budget.statement.summary.line'].invalidate_model()
        return True

    def _check_sources_approved(self, records):
        """Skip inactive records; raise if any active source isn't 'approved'.
        Returns the active-only recordset for the caller to iterate on.
        """
        if not records:
            return records

        # Skip inactive if the model has an 'active' field
        if 'active' in records._fields:
            active_records = records.filtered(lambda r: r.active)
            if not active_records:
                raise ValidationError(_(
                    "All matching source record(s) are archived (inactive). "
                    "No data available to fetch."
                ))
            records = active_records

        not_approved = records.filtered(lambda r: r.state != 'approved')
        if not_approved:
            state_sel = dict(not_approved._fields['state']._description_selection(self.env))
            details = "\n".join(
                "- %s | Organization: %s | State: %s" % (
                    r.name or '/',
                    r.segment1.display_name if 'segment1' in r._fields and r.segment1 else '-',
                    state_sel.get(r.state, r.state or '-'),
                )
                for r in not_approved
            )
            raise ValidationError(_(
                "The following record(s) are not in Approved state:\n%s"
            ) % details)

        return records


    def fetch_consolidated_general_content(self):
        self.ensure_one()

        statement = self

        if statement.record_type != 'consolidated':
            raise UserError(_('This action only works for consolidated records.'))

        FiscalYear = self.env['account.fiscal.year']

        current_fy = statement.fiscal_year_id
        fy_start = current_fy.date_from.replace(month=1, day=1)
        fy_end = current_fy.date_from.replace(month=12, day=31)

        target_fy = FiscalYear.search([
            ('date_from', '>=', fy_start),
            ('date_to', '<=', fy_end),
        ], limit=1)

        if not target_fy:
            return True

        domain = [
            ('id', '!=', statement.id),
            ('fiscal_year_id', '=', target_fy.id),
        ]

        if statement.menu_category == 'recurrent_consolidated':

            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'recurrent'),
                ('tier', 'in', ['tier1', 'tier2']),
                ('segment1', 'child_of', statement.segment1.id),
            ]

        elif statement.menu_category == 'capital_consolidated':

            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'capital'),
                ('tier', 'in', ['tier1', 'tier2']),
                ('segment1', 'child_of', statement.segment1.id),
            ]

        elif statement.menu_category == 'overall_consolidated':

            domain += [
                ('record_type', '=', 'consolidated'),
                ('menu_category', 'in', [
                    'state_recurrent_consolidated',
                    'state_capital_consolidated',
                ]),
            ]

        elif statement.menu_category == 'state_budget_statement':

            domain += [
                ('value_type', 'in', [
                    'state_recurrent',
                    'state_capital',
                    'ebf',
                ]),
            ]

        source_statements = self.env['budget.statement'].search(domain)
        self._check_sources_approved(source_statements)
        html_parts = source_statements.mapped('general_content')
        html_parts = [html for html in html_parts if html]

        statement.general_content = "<br/><br/><br/><br/>".join(html_parts)

        return True


    def fetch_state_consolidated_general_content(self):
        self.ensure_one()

        statement = self

        if statement.record_type != 'consolidated':
            raise UserError(_('This action only works for consolidated records.'))

        FiscalYear = self.env['account.fiscal.year']

        current_fy = statement.fiscal_year_id
        fy_start = current_fy.date_from.replace(month=1, day=1)
        fy_end = current_fy.date_from.replace(month=12, day=31)

        target_fy = FiscalYear.search([
            ('date_from', '>=', fy_start),
            ('date_to', '<=', fy_end),
        ], limit=1)

        if not target_fy:
            return True

        domain = [
            ('id', '!=', statement.id),
            ('fiscal_year_id', '=', target_fy.id),
        ]

        if statement.menu_category == 'state_recurrent_consolidated':

            domain += [
                ('record_type', '=', 'consolidated'),
                ('menu_category', '=', 'recurrent_consolidated'),
            ]

        elif statement.menu_category == 'state_capital_consolidated':

            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'capital'),
                ('tier', '=', 'tier1'),
            ]

        elif statement.menu_category == 'state_budget_statement':

            domain += [
                ('value_type', 'in', [
                    'state_recurrent',
                    'state_capital',
                    'ebf',
                ]),
            ]

        source_statements = self.env['budget.statement'].search(domain)
        self._check_sources_approved(source_statements)

        html_parts = source_statements.mapped('general_content')
        html_parts = [html for html in html_parts if html]

        statement.general_content = "<br/><br/><br/><br/><br/>".join(html_parts)

        return True



class BudgetBaseLine(models.AbstractModel):
    _name = 'budget.base.line'
    _description = 'Budget Base Line'

    statement_id = fields.Many2one('budget.statement', ondelete='cascade')

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type"
    )

    preparation_l1_id = fields.Many2one(
        'budget.preparation.l1',
        string="Preparation L1",
        ondelete='set null',
        # compute='_compute_preparation_l1_id',
        # store=True, readonly=False,          # fetch value is kept; compute only fills blanks
        help="Source Budget Preparation L1 record this statement line was "
             "fetched from (empty for planning-sourced lines).",
    )

    company_id = fields.Many2one(
        related='statement_id.company_id',
        store=True,
        readonly=True
    )

    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True
    )

    fy_minus_2_approved = fields.Monetary(string="FY-2 Approved")
    fy_minus_2_actual = fields.Monetary(string="Actual")
    fy_minus_1_approved = fields.Monetary(string="FY-1 Approved")
    fy_approved = fields.Monetary(string="Approved")
    fy_plus_1_approved = fields.Monetary(string="FY+1 Approved")
    fy_plus_2_approved = fields.Monetary(string="FY+2 Approved")

    @api.depends('statement_id.fiscal_year_id', 'budget_ceiling_type_id','segment1', 'account_id')
    def _compute_preparation_l1_id(self):
        Prep = self.env['budget.preparation'].sudo()
        for rec in self:
            if rec.preparation_l1_id:
                continue                       # keep fetched / existing value
            l1 = self.env['budget.preparation.l1']
            fy = rec.statement_id.fiscal_year_id
            if fy and rec.budget_ceiling_type_id and rec.segment1 and rec.account_id:
                prep = Prep.search([
                    ('budget_ceiling_type_id', '=', rec.budget_ceiling_type_id.id),
                    ('segment1', '=', rec.segment1.id),
                    ('fiscal_year_id', '=', fy.id),
                ], limit=1)
                if prep:
                    l1 = prep.preparation_l1_ids.filtered(
                        lambda l: any(
                            d.account_id == rec.account_id
                            for d in l.budget_preparation_l2_current_ids
                        )
                    )[:1]
            rec.preparation_l1_id = l1


class BudgetStatementRevenueLine(models.Model):
    _name = 'budget.statement.revenue.line'
    _inherit = 'budget.base.line'
    _description = 'Revenue Line'

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")
    account_id = fields.Many2one("account.account", string="Account",domain="[('company_ids', 'in', [company_id])]",context={'show_parent_account': True})


    preparation_l1_id = fields.Many2one(
        'budget.preparation.l1', string="Preparation L1", ondelete='set null',
        compute='_compute_preparation_l1_id', store=True, readonly=False,
    )
    revenue_minus2_ids = fields.One2many(
        'budget.statement.revenue.detail',
        'revenue_line_id',
        domain=[('year_type', '=', 'minus_2')]
    )

    revenue_minus1_ids = fields.One2many(
        'budget.statement.revenue.detail',
        'revenue_line_id',
        domain=[('year_type', '=', 'minus_1')]
    )

    revenue_current_ids = fields.One2many(
        'budget.statement.revenue.detail',
        'revenue_line_id',
        domain=[('year_type', '=', 'current')]
    )



    tier = fields.Selection(
        related='statement_id.tier',
        store=True,
        readonly=True
    )

    value_type = fields.Selection(
        related='statement_id.value_type',
        store=True,
        readonly=True
    )

    record_type = fields.Selection(
        related='statement_id.record_type',
        string="Record Type",
        store=True
    )

    menu_category = fields.Selection(
        related='statement_id.menu_category',
        store=True,
        readonly=True
    )



    fy_minus_2_approved = fields.Monetary(
        string="FY-2 Approved",

    )
    fy_minus_1_approved = fields.Monetary(
        string="FY-1 Approved",

    )
    fy_approved = fields.Monetary(
        string="Approved",

    )
    fy_plus_1_approved = fields.Monetary(
        string="FY+1 Approved",

    )
    fy_plus_2_approved = fields.Monetary(
        string="FY+2 Approved",

    )

    sub_group_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_sub_group_id',
        store=True,
    )

    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_sub_group_id(self):
        for line in self:
            account = line.account_id.with_context(
                show_parent_account=True
            ).sudo() if line.account_id else False

            line.sub_group_id = (
                account.account_chapter_id
                if account and account.account_chapter_id
                else False
            )



    def _open_detail(self, year_type):
        self.ensure_one()

        action_map = {
            'minus_2': 'tbip_budget_control.action_budget_statement_revenue_minus2',
            'minus_1': 'tbip_budget_control.action_budget_statement_revenue_minus1',
            'current': 'tbip_budget_control.action_budget_statement_revenue_current',

        }

        action = self.env.ref(action_map[year_type]).read()[0]
        action['res_id'] = self.id
        action['context'] = {'default_year_type': year_type, 'default_detail_type': 'revenue'}
        return action

    def action_open_minus2(self): return self._open_detail('minus_2')
    def action_open_minus1(self): return self._open_detail('minus_1')
    def action_open_current(self): return self._open_detail('current')


    def action_fetch_from_preparation(self):
        pass
        # for rec in self:

    def action_fetch_from_preparation_minus2(self):
        for rec in self:
            BudgetPreparation = self.env['budget.preparation']
            BudgetPlanning = self.env['budget.planning']
            FiscalYear = self.env['account.fiscal.year']

            ceiling_type = rec.budget_ceiling_type_id
            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type

            segment1 = rec.statement_id.segment1
            current_fy = rec.statement_id.fiscal_year_id

            minus2_date = current_fy.date_from - relativedelta(years=2)

            fy_start = minus2_date.replace(month=1, day=1)
            fy_end = minus2_date.replace(month=12, day=31)

            minus2_fy = FiscalYear.search([
                ('date_from', '>=', fy_start),
                ('date_to', '<=', fy_end)
            ], limit=1)

            if not minus2_fy:
                continue

            line_vals = []

            # Ceiling types whose data lives in budget.planning (not budget.preparation),
            # mapped to the budget_category to filter on.
            PLANNING_CATEGORY_BY_CEILING = {
                'technical_revenue': 'technical_budget',
                'technical_expenditure': 'technical_budget',
                'extra_budgetary_funds': 'extra_budgetary_funds',
            }

            # =====================================================
            # NON-PLANNING TYPES -> FETCH FROM PREPARATION
            # =====================================================

            if ceiling_type_code not in PLANNING_CATEGORY_BY_CEILING:

                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', minus2_fy.id)
                ], limit=1)

                print("-----------------------------------preparation", preparation)

                if preparation:

                    for line in preparation.preparation_l1_ids:

                        for val in line.budget_preparation_l2_current_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_2',

                                'segment1': preparation.segment1.id,
                                'segment2': val.segment2.id,
                                'segment3': val.segment3.id,
                                'segment4': val.segment4.id,
                                'segment5': val.segment5.id,
                                'segment6': val.segment6.id,
                                'segment7': val.segment7.id,
                                'segment8': val.segment8.id,
                                'segment9': val.segment9.id,
                                'segment10': val.segment10.id,

                                'account_id': val.account_id.with_context(
                                    show_parent_account=True
                                ).id,

                                'current_amount':
                                    val.current_year_approved or 0.0,

                                'plus_1_amount':
                                    val.plus_1_approved or 0.0,

                                'plus_2_amount':
                                    val.plus_2_approved or 0.0,
                            }))

            # =====================================================
            # PLANNING TYPES (technical / EBF) -> FETCH FROM PLANNING
            # =====================================================

            else:

                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]

                planning = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', minus2_fy.id)
                ], limit=1)

                print("-----------------------------------planning", planning)

                if planning:

                    planning_lines = planning.planning_line_ids.filtered(
                        lambda l:
                        ceiling_type_id in l.budget_type_id.budget_ceiling_type_ids.ids
                    )

                    for line in planning_lines:

                        for detail in line.detail_line_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_2',
                                'segment1': planning.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,
                                'account_id': detail.account_id.with_context(show_parent_account=True).id,
                                'current_amount':detail.amt_current or 0.0,
                                'plus_1_amount':detail.amt_plus_1 or 0.0,
                                'plus_2_amount':detail.amt_plus_2 or 0.0,
                            }))

            print("-----------------------------------line_vals", line_vals)
            rec.revenue_minus2_ids = [(5, 0, 0)] + line_vals


    def action_fetch_from_preparation_minus1(self):
        for rec in self:

            BudgetPreparation = self.env['budget.preparation']
            BudgetPlanning = self.env['budget.planning']
            FiscalYear = self.env['account.fiscal.year']

            ceiling_type = rec.budget_ceiling_type_id
            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type

            segment1 = rec.statement_id.segment1
            current_fy = rec.statement_id.fiscal_year_id

            minus1_date = current_fy.date_from - relativedelta(years=1)

            fy_start = minus1_date.replace(month=1, day=1)
            fy_end = minus1_date.replace(month=12, day=31)

            minus1_fy = FiscalYear.search([
                ('date_from', '>=', fy_start),
                ('date_to', '<=', fy_end)
            ], limit=1)

            print("------------------minus1_fy----------------------", minus1_fy)

            if not minus1_fy:
                continue

            line_vals = []

            # Ceiling types whose data lives in budget.planning (not budget.preparation),
            # mapped to the budget_category to filter on.
            PLANNING_CATEGORY_BY_CEILING = {
                'technical_revenue': 'technical_budget',
                'technical_expenditure': 'technical_budget',
                'extra_budgetary_funds': 'extra_budgetary_funds',
            }

            # =====================================================
            # NON-PLANNING TYPES -> FETCH FROM PREPARATION
            # =====================================================

            if ceiling_type_code not in PLANNING_CATEGORY_BY_CEILING:

                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', minus1_fy.id)
                ], limit=1)

                print("------------------preparation----------------------", preparation)

                if preparation:

                    for line in preparation.preparation_l1_ids:

                        for val in line.budget_preparation_l2_current_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_1',

                                'segment1': preparation.segment1.id,
                                'segment2': val.segment2.id,
                                'segment3': val.segment3.id,
                                'segment4': val.segment4.id,
                                'segment5': val.segment5.id,
                                'segment6': val.segment6.id,
                                'segment7': val.segment7.id,
                                'segment8': val.segment8.id,
                                'segment9': val.segment9.id,
                                'segment10': val.segment10.id,

                                'account_id': val.account_id.with_context(
                                    show_parent_account=True
                                ).id,

                                'current_amount':
                                    val.current_year_approved or 0.0,

                                'plus_1_amount':
                                    val.plus_1_approved or 0.0,

                                'plus_2_amount':
                                    val.plus_2_approved or 0.0,
                            }))

            # =====================================================
            # PLANNING TYPES (technical / EBF) -> FETCH FROM PLANNING
            # =====================================================

            else:

                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]

                planning = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', minus1_fy.id)
                ], limit=1)

                print("-----------------------------------planning", planning)

                if planning:

                    planning_lines = planning.planning_line_ids.filtered(
                        lambda l:
                        ceiling_type_id in l.budget_type_id.budget_ceiling_type_ids.ids
                    )

                    for line in planning_lines:

                        for detail in line.detail_line_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_1',
                                'segment1': planning.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,
                                'account_id': detail.account_id.with_context(show_parent_account=True).id,
                                'current_amount':detail.amt_current or 0.0,
                                'plus_1_amount':detail.amt_plus_1 or 0.0,
                                'plus_2_amount':detail.amt_plus_2 or 0.0,
                            }))

            print("-----------------------------------line_vals", line_vals)
            rec.revenue_minus1_ids = [(5, 0, 0)] + line_vals



    def action_fetch_from_preparation_current(self):
        for rec in self:

            BudgetPreparation = self.env['budget.preparation']
            BudgetPlanning = self.env['budget.planning']
            FiscalYear = self.env['account.fiscal.year']

            ceiling_type = rec.budget_ceiling_type_id
            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type

            segment1 = rec.statement_id.segment1
            current_fy = rec.statement_id.fiscal_year_id

            current_date = current_fy.date_from

            fy_start = current_date.replace(month=1, day=1)
            fy_end = current_date.replace(month=12, day=31)

            current_fy = FiscalYear.search([
                ('date_from', '>=', fy_start),
                ('date_to', '<=', fy_end)
            ], limit=1)

            if not current_fy:
                continue

            line_vals = []

            # Ceiling types whose data lives in budget.planning (not budget.preparation),
            # mapped to the budget_category to filter on.
            PLANNING_CATEGORY_BY_CEILING = {
                'technical_revenue': 'technical_budget',
                'technical_expenditure': 'technical_budget',
                'extra_budgetary_funds': 'extra_budgetary_funds',
            }

            # =====================================================
            # NON-PLANNING TYPES -> FETCH FROM PREPARATION
            # =====================================================

            if ceiling_type_code not in PLANNING_CATEGORY_BY_CEILING:

                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', current_fy.id)
                ], limit=1)

                print("-----------------------------------preparation", preparation)

                if preparation:

                    for line in preparation.preparation_l1_ids:

                        for val in line.budget_preparation_l2_current_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'current',

                                'segment1': preparation.segment1.id,
                                'segment2': val.segment2.id,
                                'segment3': val.segment3.id,
                                'segment4': val.segment4.id,
                                'segment5': val.segment5.id,
                                'segment6': val.segment6.id,
                                'segment7': val.segment7.id,
                                'segment8': val.segment8.id,
                                'segment9': val.segment9.id,
                                'segment10': val.segment10.id,

                                'account_id': val.account_id.with_context(
                                    show_parent_account=True
                                ).id,



                                'current_amount':
                                    val.current_year_approved or 0.0,

                                'plus_1_amount':
                                    val.plus_1_approved or 0.0,

                                'plus_2_amount':
                                    val.plus_2_approved or 0.0,
                            }))

            # =====================================================
            # PLANNING TYPES (technical / EBF) -> FETCH FROM PLANNING
            # =====================================================

            else:

                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]

                planning_records = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', current_fy.id),
                ])

                print("----------------planning records----------------",
                      planning_records)

                for planning in planning_records:
                    for planning_line in planning.planning_line_ids:

                        # ceiling type match
                        if ceiling_type_id not in \
                                planning_line.budget_type_id\
                                .budget_ceiling_type_ids.ids:
                            print("########################################",ceiling_type_id)

                            continue

                        for detail in planning_line.detail_line_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'current',

                                'segment1': detail.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,
                                'account_id': detail.account_id.id,
                                'current_amount':detail.amt_current or 0.0,
                                'plus_1_amount':detail.amt_plus_1 or 0.0,
                                'plus_2_amount':detail.amt_plus_2 or 0.0,
                            }))

            rec.revenue_current_ids = [(5, 0, 0)] + line_vals



    def action_fetch_consolidated_minus2(self):
        return self._fetch_consolidated_details('minus_2')

    def action_fetch_consolidated_minus1(self):
        return self._fetch_consolidated_details('minus_1')

    def action_fetch_consolidated_current(self):
        return self._fetch_consolidated_details('current')



    def _fetch_consolidated_details(self, year_type):
        self.ensure_one()

        statement = self.statement_id

        if statement.record_type != 'consolidated':
            raise UserError(_(
                'This action only works for consolidated records.'
            ))

        value_types = []
        menu_categories = []
        record_type = 'individual'

        if statement.menu_category == 'recurrent_consolidated':
            value_types = ['recurrent']

        elif statement.menu_category == 'capital_consolidated':
            value_types = ['capital']

        elif statement.menu_category == 'overall_consolidated':
            value_types = ['state_recurrent', 'state_capital']

            menu_categories = [
                'state_recurrent_consolidated',
                'state_capital_consolidated',
            ]

            record_type = 'consolidated'

        elif statement.menu_category == 'state_budget_statement':
            # Aggregates state-level consolidations + individual EBF.
            # value_type alone uniquely identifies all three sources.
            # Skip record_type / menu_category filters because EBF
            # individuals have no menu_category and a different record_type.
            value_types = ['state_recurrent', 'state_capital', 'ebf']
            record_type = False

        detail_model = self.env['budget.statement.revenue.detail']

        # Remove existing lines
        old_lines = detail_model.search([
            ('revenue_line_id', '=', self.id),
            ('year_type', '=', year_type),
        ])

        old_lines.unlink()

        FiscalYear = self.env['account.fiscal.year']

        current_fy = statement.fiscal_year_id

        if year_type == 'minus_2':
            target_date = current_fy.date_from - relativedelta(years=2)

        elif year_type == 'minus_1':
            target_date = current_fy.date_from - relativedelta(years=1)

        else:
            target_date = current_fy.date_from

        fy_start = target_date.replace(month=1, day=1)
        fy_end = target_date.replace(month=12, day=31)

        target_fy = FiscalYear.search([
            ('date_from', '>=', fy_start),
            ('date_to', '<=', fy_end),
        ], limit=1)

        if not target_fy:
            return True

        segment1 = statement.segment1

        domain = [
            ('id', '!=', statement.id),
            ('fiscal_year_id', '=', target_fy.id),
        ]

        if record_type:
            domain.append(('record_type', '=', record_type))

        # Apply segment and tier filters only for non-top-level consolidated.
        # Top-level menus (overall, state_budget_statement) aggregate
        # across segments, so the segment/tier filters would over-restrict.
        if statement.menu_category not in (
            'overall_consolidated', 'state_budget_statement'
        ):

            domain.extend([
                ('tier', 'in', ['tier1', 'tier2']),
                ('segment1', 'child_of', segment1.id),
            ])

        if value_types:
            domain.append(('value_type', 'in', value_types))

        if menu_categories:
            domain.append(('menu_category', 'in', menu_categories))

        source_statements = self.env[
            'budget.statement'
        ].search(domain)

        source_lines = self.env[
            'budget.statement.revenue.line'
        ].search([
            ('statement_id', 'in', source_statements.ids),
            ('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id),
        ])

        source_details = detail_model.search([
            ('revenue_line_id', 'in', source_lines.ids),
            ('year_type', '=', 'current'),
        ])

        vals_list = []

        for line in source_details:

            vals_list.append({
                'revenue_line_id': self.id,
                'year_type': year_type,

                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.account_id.id,
                'current_amount': line.current_amount or 0.0,
                'plus_1_amount': line.plus_1_amount or 0.0,
                'plus_2_amount': line.plus_2_amount or 0.0,
            })

        if vals_list:
            detail_model.create(vals_list)

        return True



    #STATE BUDGET CONSOLIDATION

    def action_fetch_state_consolidated_minus2(self):
        return self._fetch_state_consolidated_details('minus_2')


    def action_fetch_state_consolidated_minus1(self):
        return self._fetch_state_consolidated_details('minus_1')


    def action_fetch_state_consolidated_current(self):
        return self._fetch_state_consolidated_details('current')



    def _fetch_state_consolidated_details(self, year_type):
        self.ensure_one()

        statement = self.statement_id
        if statement.record_type != 'consolidated':
            raise UserError(_(
                'This action only works for consolidated records.'
            ))

        detail_model = self.env['budget.statement.revenue.detail']

        old_lines = detail_model.search([
            ('revenue_line_id', '=', self.id),
            ('year_type', '=', year_type),
        ])

        old_lines.unlink()
        FiscalYear = self.env['account.fiscal.year']

        current_fy = statement.fiscal_year_id

        if year_type == 'minus_2':
            target_date = current_fy.date_from - relativedelta(years=2)

        elif year_type == 'minus_1':
            target_date = current_fy.date_from - relativedelta(years=1)

        else:
            target_date = current_fy.date_from

        fy_start = target_date.replace(month=1, day=1)
        fy_end = target_date.replace(month=12, day=31)

        target_fy = FiscalYear.search([
            ('date_from', '>=', fy_start),
            ('date_to', '<=', fy_end),
        ], limit=1)

        if not target_fy:
            return True



        domain = [
            ('id', '!=', statement.id),
            ('fiscal_year_id', '=', target_fy.id),
        ]



        if statement.menu_category == 'state_recurrent_consolidated':

            domain += [
                ('record_type', '=', 'consolidated'),
                ('menu_category', '=', 'recurrent_consolidated'),
            ]

        elif statement.menu_category == 'state_capital_consolidated':

            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'capital'),
                ('tier', '=', 'tier1'),
            ]

        source_statements = self.env[
            'budget.statement'
        ].search(domain)


        source_lines = self.env[
            'budget.statement.revenue.line'
        ].search([
            ('statement_id', 'in', source_statements.ids),
            ('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id),
        ])



        source_details = detail_model.search([
            ('revenue_line_id', 'in', source_lines.ids),
            ('year_type', '=', 'current'),
        ])

        vals_list = []

        for line in source_details:

            vals_list.append({
                'revenue_line_id': self.id,
                'year_type': year_type,

                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,

                'account_id': line.account_id.id,
                # 'approved_amount': line.approved_amount,
                'current_amount':line.current_amount or 0.0,
                'plus_1_amount':line.plus_1_amount or 0.0,
                'plus_2_amount':line.plus_2_amount or 0.0,
            })

        if vals_list:
            detail_model.create(vals_list)

        return True




# =========================================================
# EXPENDITURE LINE
# =========================================================

class BudgetStatementExpenditureLine(models.Model):
    _name = 'budget.statement.expenditure.line'
    _inherit = 'budget.base.line'
    _description = 'Expenditure Line'

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")
    account_id = fields.Many2one("account.account", string="Account",domain="[('company_ids', 'in', [company_id])]",context={'show_parent_account': True})

    preparation_l1_id = fields.Many2one(
        'budget.preparation.l1', string="Preparation L1", ondelete='set null',
        compute='_compute_preparation_l1_id', store=True, readonly=False,
    )
    expenditure_minus2_ids = fields.One2many(
        'budget.statement.expenditure.detail',
        'expenditure_line_id',
        domain=[('year_type', '=', 'minus_2')]
    )

    expenditure_minus1_ids = fields.One2many(
        'budget.statement.expenditure.detail',
        'expenditure_line_id',
        domain=[('year_type', '=', 'minus_1')]
    )

    expenditure_current_ids = fields.One2many(
        'budget.statement.expenditure.detail',
        'expenditure_line_id',
        domain=[('year_type', '=', 'current')]
    )

    tier = fields.Selection(
        related='statement_id.tier',
        store=True,
        readonly=True
    )

    value_type = fields.Selection(
        related='statement_id.value_type',
        store=True,
        readonly=True
    )

    # record_type = fields.Selection([
    #     ('individual', 'Individual'),
    #     ('consolidated', 'Consolidated'),
    # ], related='statement_id.record_type', string="Record Type")

    record_type = fields.Selection(
        related='statement_id.record_type',
        string="Record Type",
        store=True
    )

    menu_category = fields.Selection(
        related='statement_id.menu_category',
        store=True,
        readonly=True
    )

    fy_minus_2_approved = fields.Monetary(
        string="FY-2 Approved"

    )
    fy_minus_1_approved = fields.Monetary(
        string="FY-1 Approved",

    )
    fy_approved = fields.Monetary(
        string="Approved",

    )
    fy_plus_1_approved = fields.Monetary(
        string="FY+1 Approved",

    )
    fy_plus_2_approved = fields.Monetary(
        string="FY+2 Approved",

    )

    sub_group_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_sub_group_id',
        store=True,
    )

    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_sub_group_id(self):
        for line in self:
            account = line.account_id.with_context(
                show_parent_account=True
            ).sudo() if line.account_id else False

            line.sub_group_id = (
                account.account_chapter_id
                if account and account.account_chapter_id
                else False
            )


    def _open_detail(self, year_type):
        self.ensure_one()

        action_map = {
            'minus_2': 'tbip_budget_control.action_budget_statement_expenditure_minus2',
            'minus_1': 'tbip_budget_control.action_budget_statement_expenditure_minus1',
            'current': 'tbip_budget_control.action_budget_statement_expenditure_current',
        }

        action = self.env.ref(action_map[year_type]).read()[0]
        action['res_id'] = self.id
        action['context'] = {'default_year_type': year_type, 'default_detail_type': 'expenditure'}
        return action

    def action_open_minus2(self): return self._open_detail('minus_2')
    def action_open_minus1(self): return self._open_detail('minus_1')
    def action_open_current(self): return self._open_detail('current')


    def action_fetch_from_preparation_expenditure_minus2(self):
        for rec in self:

            BudgetPreparation = self.env['budget.preparation']
            BudgetPlanning = self.env['budget.planning']
            FiscalYear = self.env['account.fiscal.year']

            ceiling_type = rec.budget_ceiling_type_id
            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type

            segment1 = rec.statement_id.segment1
            current_fy = rec.statement_id.fiscal_year_id

            minus2_date = current_fy.date_from - relativedelta(years=2)

            fy_start = minus2_date.replace(month=1, day=1)
            fy_end = minus2_date.replace(month=12, day=31)

            minus2_fy = FiscalYear.search([
                ('date_from', '>=', fy_start),
                ('date_to', '<=', fy_end)
            ], limit=1)

            if not minus2_fy:
                continue

            line_vals = []

            # Ceiling types whose data lives in budget.planning (not budget.preparation),
            # mapped to the budget_category to filter on.
            PLANNING_CATEGORY_BY_CEILING = {
                'technical_revenue': 'technical_budget',
                'technical_expenditure': 'technical_budget',
                'extra_budgetary_funds': 'extra_budgetary_funds',
            }

            # =====================================================
            # NON-PLANNING TYPES -> FETCH FROM PREPARATION
            # =====================================================

            if ceiling_type_code not in PLANNING_CATEGORY_BY_CEILING:

                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', minus2_fy.id)
                ], limit=1)

                if preparation:

                    for line in preparation.preparation_l1_ids:

                        for val in line.budget_preparation_l2_current_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_2',

                                'segment1': preparation.segment1.id,
                                'segment2': val.segment2.id,
                                'segment3': val.segment3.id,
                                'segment4': val.segment4.id,
                                'segment5': val.segment5.id,
                                'segment6': val.segment6.id,
                                'segment7': val.segment7.id,
                                'segment8': val.segment8.id,
                                'segment9': val.segment9.id,
                                'segment10': val.segment10.id,

                                'account_id': val.account_id.with_context(
                                    show_parent_account=True
                                ).id,

                                'current_amount':
                                    val.current_year_approved or 0.0,

                                'plus_1_amount':
                                    val.plus_1_approved or 0.0,

                                'plus_2_amount':
                                    val.plus_2_approved or 0.0,
                            }))

            # =====================================================
            # PLANNING TYPES (technical / EBF) -> FETCH FROM PLANNING
            # =====================================================

            else:

                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]

                planning_records = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', minus2_fy.id)
                ])


                for planning in planning_records:

                    for planning_line in planning.planning_line_ids:

                        if ceiling_type_id not in \
                                planning_line.budget_type_id\
                                .budget_ceiling_type_ids.ids:
                            continue

                        for detail in planning_line.detail_line_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_2',

                                'segment1': detail.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,

                                'account_id': detail.account_id.id,

                                'current_amount':
                                    detail.amt_current or 0.0,

                                'plus_1_amount':
                                    detail.amt_plus_1 or 0.0,

                                'plus_2_amount':
                                    detail.amt_plus_2 or 0.0,
                            }))

            rec.expenditure_minus2_ids = [(5, 0, 0)] + line_vals


    def action_fetch_from_preparation_expenditure_minus1(self):
        for rec in self:

            BudgetPreparation = self.env['budget.preparation']
            BudgetPlanning = self.env['budget.planning']
            FiscalYear = self.env['account.fiscal.year']

            ceiling_type = rec.budget_ceiling_type_id
            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type

            segment1 = rec.statement_id.segment1
            current_fy = rec.statement_id.fiscal_year_id

            minus1_date = current_fy.date_from - relativedelta(years=1)

            fy_start = minus1_date.replace(month=1, day=1)
            fy_end = minus1_date.replace(month=12, day=31)

            minus1_fy = FiscalYear.search([
                ('date_from', '>=', fy_start),
                ('date_to', '<=', fy_end)
            ], limit=1)

            if not minus1_fy:
                continue

            line_vals = []

            # Ceiling types whose data lives in budget.planning (not budget.preparation),
            # mapped to the budget_category to filter on.
            PLANNING_CATEGORY_BY_CEILING = {
                'technical_revenue': 'technical_budget',
                'technical_expenditure': 'technical_budget',
                'extra_budgetary_funds': 'extra_budgetary_funds',
            }

            # =====================================================
            # NON-PLANNING TYPES -> FETCH FROM PREPARATION
            # =====================================================

            if ceiling_type_code not in PLANNING_CATEGORY_BY_CEILING:

                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', minus1_fy.id)
                ], limit=1)


                if preparation:

                    for line in preparation.preparation_l1_ids:

                        for val in line.budget_preparation_l2_current_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_1',

                                'segment1': preparation.segment1.id,
                                'segment2': val.segment2.id,
                                'segment3': val.segment3.id,
                                'segment4': val.segment4.id,
                                'segment5': val.segment5.id,
                                'segment6': val.segment6.id,
                                'segment7': val.segment7.id,
                                'segment8': val.segment8.id,
                                'segment9': val.segment9.id,
                                'segment10': val.segment10.id,

                                'account_id': val.account_id.with_context(
                                    show_parent_account=True
                                ).id,

                                'current_amount':
                                    val.current_year_approved or 0.0,

                                'plus_1_amount':
                                    val.plus_1_approved or 0.0,

                                'plus_2_amount':
                                    val.plus_2_approved or 0.0,
                            }))

            # =====================================================
            # PLANNING TYPES (technical / EBF) -> FETCH FROM PLANNING
            # =====================================================

            else:

                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]

                planning_records = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', minus1_fy.id)
                ])


                for planning in planning_records:

                    for planning_line in planning.planning_line_ids:

                        if ceiling_type_id not in \
                                planning_line.budget_type_id\
                                .budget_ceiling_type_ids.ids:
                            continue

                        for detail in planning_line.detail_line_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'minus_1',

                                'segment1': detail.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,

                                'account_id': detail.account_id.id,

                                'current_amount':
                                    detail.amt_current or 0.0,

                                'plus_1_amount':
                                    detail.amt_plus_1 or 0.0,

                                'plus_2_amount':
                                    detail.amt_plus_2 or 0.0,
                            }))

            rec.expenditure_minus1_ids = [(5, 0, 0)] + line_vals


    def action_fetch_from_preparation_expenditure_current(self):
        for rec in self:

            BudgetPreparation = self.env['budget.preparation']
            BudgetPlanning = self.env['budget.planning']
            FiscalYear = self.env['account.fiscal.year']

            ceiling_type = rec.budget_ceiling_type_id
            ceiling_type_id = ceiling_type.id
            ceiling_type_code = ceiling_type.type

            segment1 = rec.statement_id.segment1
            current_fy = rec.statement_id.fiscal_year_id

            current_date = current_fy.date_from

            fy_start = current_date.replace(month=1, day=1)
            fy_end = current_date.replace(month=12, day=31)

            current_fy = FiscalYear.search([
                ('date_from', '>=', fy_start),
                ('date_to', '<=', fy_end)
            ], limit=1)

            if not current_fy:
                continue

            line_vals = []

            # Ceiling types whose data lives in budget.planning (not budget.preparation),
            # mapped to the budget_category to filter on.
            PLANNING_CATEGORY_BY_CEILING = {
                'technical_revenue': 'technical_budget',
                'technical_expenditure': 'technical_budget',
                'extra_budgetary_funds': 'extra_budgetary_funds',
            }

            # =====================================================
            # NON-PLANNING TYPES -> FETCH FROM PREPARATION
            # =====================================================

            if ceiling_type_code not in PLANNING_CATEGORY_BY_CEILING:

                preparation = BudgetPreparation.search([
                    ('budget_ceiling_type_id', '=', ceiling_type_id),
                    ('segment1', '=', segment1.id),
                    ('fiscal_year_id', '=', current_fy.id)
                ], limit=1)


                if preparation:

                    for line in preparation.preparation_l1_ids:

                        for val in line.budget_preparation_l2_current_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'current',

                                'segment1': preparation.segment1.id,
                                'segment2': val.segment2.id,
                                'segment3': val.segment3.id,
                                'segment4': val.segment4.id,
                                'segment5': val.segment5.id,
                                'segment6': val.segment6.id,
                                'segment7': val.segment7.id,
                                'segment8': val.segment8.id,
                                'segment9': val.segment9.id,
                                'segment10': val.segment10.id,

                                'account_id': val.account_id.with_context(
                                    show_parent_account=True
                                ).id,

                                'current_amount':
                                    val.current_year_approved or 0.0,

                                'plus_1_amount':
                                    val.plus_1_approved or 0.0,

                                'plus_2_amount':
                                    val.plus_2_approved or 0.0,
                            }))

            # =====================================================
            # PLANNING TYPES (technical / EBF) -> FETCH FROM PLANNING
            # =====================================================

            else:

                budget_category = PLANNING_CATEGORY_BY_CEILING[ceiling_type_code]

                planning_records = BudgetPlanning.search([
                    ('budget_category', '=', budget_category),
                    ('fiscal_year_id', '=', current_fy.id)
                ])

                for planning in planning_records:

                    for planning_line in planning.planning_line_ids:

                        if ceiling_type_id not in \
                                planning_line.budget_type_id\
                                .budget_ceiling_type_ids.ids:
                            continue

                        for detail in planning_line.detail_line_ids:

                            line_vals.append((0, 0, {
                                'year_type': 'current',

                                'segment1': detail.segment1.id,
                                'segment2': detail.segment2.id,
                                'segment3': detail.segment3.id,
                                'segment4': detail.segment4.id,
                                'segment5': detail.segment5.id,
                                'segment6': detail.segment6.id,
                                'segment7': detail.segment7.id,
                                'segment8': detail.segment8.id,
                                'segment9': detail.segment9.id,
                                'segment10': detail.segment10.id,

                                'account_id': detail.account_id.id,

                                'current_amount':
                                    detail.amt_current or 0.0,

                                'plus_1_amount':
                                    detail.amt_plus_1 or 0.0,

                                'plus_2_amount':
                                    detail.amt_plus_2 or 0.0,
                            }))

            rec.expenditure_current_ids = [(5, 0, 0)] + line_vals


    def action_fetch_consolidated_minus2(self):
        return self._fetch_consolidated_details('minus_2')


    def action_fetch_consolidated_minus1(self):
        return self._fetch_consolidated_details('minus_1')


    def action_fetch_consolidated_current(self):
        return self._fetch_consolidated_details('current')


    def _fetch_consolidated_details(self, year_type):
        self.ensure_one()

        statement = self.statement_id

        if statement.record_type != 'consolidated':
            raise UserError(_(
                'This action only works for consolidated records.'
            ))

        value_types = []
        menu_categories = []
        record_type = 'individual'

        if statement.menu_category == 'recurrent_consolidated':
            value_types = ['recurrent']

        elif statement.menu_category == 'capital_consolidated':
            value_types = ['capital']

        elif statement.menu_category == 'overall_consolidated':
            value_types = ['state_recurrent', 'state_capital']

            menu_categories = [
                'state_recurrent_consolidated',
                'state_capital_consolidated',
            ]

            record_type = 'consolidated'

        elif statement.menu_category == 'state_budget_statement':
            # Aggregates state-level consolidations + individual EBF.
            # value_type alone uniquely identifies all three sources.
            # Skip record_type / menu_category filters because EBF
            # individuals have no menu_category and a different record_type.
            value_types = ['state_recurrent', 'state_capital', 'ebf']
            record_type = False

        detail_model = self.env['budget.statement.expenditure.detail']


        old_lines = detail_model.search([
            ('expenditure_line_id', '=', self.id),
            ('year_type', '=', year_type),
        ])

        old_lines.unlink()

        FiscalYear = self.env['account.fiscal.year']

        current_fy = statement.fiscal_year_id

        if year_type == 'minus_2':
            target_date = current_fy.date_from - relativedelta(years=2)

        elif year_type == 'minus_1':
            target_date = current_fy.date_from - relativedelta(years=1)

        else:
            target_date = current_fy.date_from

        fy_start = target_date.replace(month=1, day=1)
        fy_end = target_date.replace(month=12, day=31)

        target_fy = FiscalYear.search([
            ('date_from', '>=', fy_start),
            ('date_to', '<=', fy_end),
        ], limit=1)

        if not target_fy:
            return True

        segment1 = statement.segment1

        domain = [
            ('id', '!=', statement.id),
            ('fiscal_year_id', '=', target_fy.id),
        ]

        if record_type:
            domain.append(('record_type', '=', record_type))

        # Apply segment and tier filters only for non-top-level consolidated.
        # Top-level menus (overall, state_budget_statement) aggregate
        # across segments, so the segment/tier filters would over-restrict.
        if statement.menu_category not in (
            'overall_consolidated', 'state_budget_statement'
        ):

            domain.extend([
                ('tier', 'in', ['tier1', 'tier2']),
                ('segment1', 'child_of', segment1.id),
            ])

        if value_types:
            domain.append(('value_type', 'in', value_types))

        if menu_categories:
            domain.append(('menu_category', 'in', menu_categories))

        source_statements = self.env[
            'budget.statement'
        ].search(domain)

        source_lines = self.env[
            'budget.statement.expenditure.line'
        ].search([
            ('statement_id', 'in', source_statements.ids),
            ('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id),
        ])

        source_details = detail_model.search([
            ('expenditure_line_id', 'in', source_lines.ids),
            ('year_type', '=', 'current'),
        ])

        vals_list = []

        for line in source_details:

            vals_list.append({
                'expenditure_line_id': self.id,
                'year_type': year_type,

                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.account_id.id,
                'current_amount': line.current_amount or 0.0,
                'plus_1_amount': line.plus_1_amount or 0.0,
                'plus_2_amount': line.plus_2_amount or 0.0,
            })

        if vals_list:
            detail_model.create(vals_list)

        return True




    def action_fetch_state_consolidated_minus2(self):
        return self._fetch_state_consolidated_details('minus_2')


    def action_fetch_state_consolidated_minus1(self):
        return self._fetch_state_consolidated_details('minus_1')


    def action_fetch_state_consolidated_current(self):
        return self._fetch_state_consolidated_details('current')



    def _fetch_state_consolidated_details(self, year_type):
        self.ensure_one()

        statement = self.statement_id

        if statement.record_type != 'consolidated':
            raise UserError(_(
                'This action only works for consolidated records.'
            ))

        detail_model = self.env['budget.statement.expenditure.detail']

        old_lines = detail_model.search([
            ('expenditure_line_id', '=', self.id),
            ('year_type', '=', year_type),
        ])

        old_lines.unlink()


        FiscalYear = self.env['account.fiscal.year']

        current_fy = statement.fiscal_year_id

        if year_type == 'minus_2':
            target_date = current_fy.date_from - relativedelta(years=2)

        elif year_type == 'minus_1':
            target_date = current_fy.date_from - relativedelta(years=1)

        else:
            target_date = current_fy.date_from

        fy_start = target_date.replace(month=1, day=1)
        fy_end = target_date.replace(month=12, day=31)

        target_fy = FiscalYear.search([
            ('date_from', '>=', fy_start),
            ('date_to', '<=', fy_end),
        ], limit=1)

        if not target_fy:
            return True


        domain = [
            ('id', '!=', statement.id),
            ('fiscal_year_id', '=', target_fy.id),
        ]

        if statement.menu_category == 'state_recurrent_consolidated':

            domain += [
                ('record_type', '=', 'consolidated'),
                ('menu_category', '=', 'recurrent_consolidated'),
            ]

        elif statement.menu_category == 'state_capital_consolidated':

            domain += [
                ('record_type', '=', 'individual'),
                ('value_type', '=', 'capital'),
                ('tier', '=', 'tier1'),
            ]

        source_statements = self.env[
            'budget.statement'
        ].search(domain)


        source_lines = self.env[
            'budget.statement.expenditure.line'
        ].search([
            ('statement_id', 'in', source_statements.ids),
            ('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id),
        ])


        source_details = detail_model.search([
            ('expenditure_line_id', 'in', source_lines.ids),
            ('year_type', '=', 'current'),
        ])

        vals_list = []

        for line in source_details:

            vals_list.append({
                'expenditure_line_id': self.id,
                'year_type': year_type,
                'segment1': line.segment1.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.account_id.id,
                # 'approved_amount': line.approved_amount,
                'current_amount':line.current_amount or 0.0,
                'plus_1_amount':line.plus_1_amount or 0.0,
                'plus_2_amount':line.plus_2_amount or 0.0,
            })

        if vals_list:
            detail_model.create(vals_list)

        return True


# =========================================================
# GENERAL LINE
# =========================================================

class BudgetStatementGeneralLine(models.Model):
    _name = 'budget.statement.general.line'
    _inherit = 'budget.base.line'
    _description = 'General Line'

    general_minus2_ids = fields.One2many(
        'budget.statement.general.detail',
        'general_line_id',
        domain=[('year_type', '=', 'minus_2')]
    )

    general_minus1_ids = fields.One2many(
        'budget.statement.general.detail',
        'general_line_id',
        domain=[('year_type', '=', 'minus_1')]
    )

    general_current_ids = fields.One2many(
        'budget.statement.general.detail',
        'general_line_id',
        domain=[('year_type', '=', 'current')]
    )

    def _open_detail(self, year_type):
        self.ensure_one()

        action_map = {
            'minus_2': 'tbip_budget_control.action_budget_statement_general_minus2',
            'minus_1': 'tbip_budget_control.action_budget_statement_general_minus1',
            'current': 'tbip_budget_control.action_budget_statement_general_current',
        }

        action = self.env.ref(action_map[year_type]).read()[0]
        action['res_id'] = self.id
        action['context'] = {'default_year_type': year_type, 'default_detail_type': 'general'}
        return action

    def action_open_minus2(self): return self._open_detail('minus_2')
    def action_open_minus1(self): return self._open_detail('minus_1')
    def action_open_current(self): return self._open_detail('current')


# =========================================================
# DETAIL MODELS
# =========================================================

class BudgetStatementRevenueDetail(models.Model):
    _name = "budget.statement.revenue.detail"
    _description = 'Budget Statement Revenue Detail'

    revenue_line_id = fields.Many2one('budget.statement.revenue.line', ondelete='cascade')
    year_type = fields.Selection([('minus_2','FY-2'),('minus_1','FY-1'),('current','Current')])

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")
    account_id = fields.Many2one('account.account', context={'show_parent_account': True})
    approved_amount = fields.Monetary()

    company_id = fields.Many2one(related='revenue_line_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id', store=True)

    fiscal_year_id = fields.Many2one(
        related='revenue_line_id.statement_id.fiscal_year_id',
        store=True
    )

    current_amount = fields.Monetary(string="Current Amount")
    plus_1_amount = fields.Monetary(string="FY+1 Amount")
    plus_2_amount = fields.Monetary(string="FY+2 Amount")



    label_current_amount = fields.Char(compute="_compute_fy_labels")
    label_plus_1_amount = fields.Char(compute="_compute_fy_labels")
    label_plus_2_amount = fields.Char(compute="_compute_fy_labels")
    budget_ceiling_type_id = fields.Many2one('budget.ceiling.type',related='revenue_line_id.budget_ceiling_type_id',store=True,string="Ceiling Type")


    @api.depends('fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:

            year = False

            if rec.fiscal_year_id:
                if rec.fiscal_year_id.date_from:
                    year = rec.fiscal_year_id.date_from.year
                elif rec.fiscal_year_id.date_to:
                    year = rec.fiscal_year_id.date_to.year

            if year:
                rec.label_current_amount = f"{year} Amount"
                rec.label_plus_1_amount = f"{year + 1} Amount"
                rec.label_plus_2_amount = f"{year + 2} Amount"

            else:
                rec.label_current_amount = "Current Amount"
                rec.label_plus_1_amount = "FY+1 Amount"
                rec.label_plus_2_amount = "FY+2 Amount"





class BudgetStatementExpenditureDetail(models.Model):
    _name = "budget.statement.expenditure.detail"
    _description = 'Budget Statement Expenditure Detail'

    expenditure_line_id = fields.Many2one('budget.statement.expenditure.line', ondelete='cascade')
    year_type = fields.Selection([('minus_2','FY-2'),('minus_1','FY-1'),('current','Current')])
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")
    account_id = fields.Many2one('account.account', context={'show_parent_account': True})
    approved_amount = fields.Monetary()

    company_id = fields.Many2one(related='expenditure_line_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id', store=True)

    fiscal_year_id = fields.Many2one(related='expenditure_line_id.statement_id.fiscal_year_id',store=True)
    current_amount = fields.Monetary(string="Current Amount")
    plus_1_amount = fields.Monetary(string="FY+1 Amount")
    plus_2_amount = fields.Monetary(string="FY+2 Amount")



    label_current_amount = fields.Char(compute="_compute_fy_labels")
    label_plus_1_amount = fields.Char(compute="_compute_fy_labels")
    label_plus_2_amount = fields.Char(compute="_compute_fy_labels")

    budget_ceiling_type_id = fields.Many2one('budget.ceiling.type',related='expenditure_line_id.budget_ceiling_type_id',store=True,string="Ceiling Type")


    @api.depends('fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:

            year = False

            if rec.fiscal_year_id:
                if rec.fiscal_year_id.date_from:
                    year = rec.fiscal_year_id.date_from.year
                elif rec.fiscal_year_id.date_to:
                    year = rec.fiscal_year_id.date_to.year

            if year:
                rec.label_current_amount = f"{year} Amount"
                rec.label_plus_1_amount = f"{year + 1} Amount"
                rec.label_plus_2_amount = f"{year + 2} Amount"

            else:
                rec.label_current_amount = "Current Amount"
                rec.label_plus_1_amount = "FY+1 Amount"
                rec.label_plus_2_amount = "FY+2 Amount"


class BudgetStatementGeneralDetail(models.Model):
    _name = "budget.statement.general.detail"
    _description = 'Budget Statement General Detail'

    general_line_id = fields.Many2one('budget.statement.general.line', ondelete='cascade')
    year_type = fields.Selection([('minus_2','FY-2'),('minus_1','FY-1'),('current','Current')])

    account_id = fields.Many2one('account.account')
    approved_amount = fields.Monetary()

    company_id = fields.Many2one(related='general_line_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id', store=True)




# =========================================================
# SUMMARY LINE
# =========================================================

class BudgetStateBudgetStatementSummaryLine(models.Model):
    _name = "budget.state.budget.statement.summary.line"
    _description = "Budget Statement Summary Line"

    statement_id = fields.Many2one(
        'budget.statement', ondelete='cascade', index=True, required=True,
    )
    company_id = fields.Many2one(
        related='statement_id.company_id', store=True, readonly=True,
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id', store=True, readonly=True,
    )

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type', string="Ceiling Type", index=True,
    )

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    account_id = fields.Many2one(
        'account.account', context={'show_parent_account': True},
    )

    fy_minus_2_approved = fields.Monetary(string="FY-2 Approved")
    fy_minus_1_approved = fields.Monetary(string="FY-1 Approved")
    fy_approved = fields.Monetary(string="Approved")
    fy_plus_1_approved = fields.Monetary(string="FY+1 Approved")
    fy_plus_2_approved = fields.Monetary(string="FY+2 Approved")

    label_fy_minus_2_approved = fields.Char(compute="_compute_fy_labels")
    label_fy_minus_1_approved = fields.Char(compute="_compute_fy_labels")
    label_fy_approved = fields.Char(compute="_compute_fy_labels")
    label_fy_plus_1_approved = fields.Char(compute="_compute_fy_labels")
    label_fy_plus_2_approved = fields.Char(compute="_compute_fy_labels")

    @api.depends('statement_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            year = False
            fy = rec.statement_id.fiscal_year_id
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            if year:
                rec.label_fy_minus_2_approved = f"{year - 2}"
                rec.label_fy_minus_1_approved = f"{year - 1}"
                rec.label_fy_approved = f"{year}"
                rec.label_fy_plus_1_approved = f"{year + 1}"
                rec.label_fy_plus_2_approved = f"{year + 2}"
            else:
                rec.label_fy_minus_2_approved = "FY-2"
                rec.label_fy_minus_1_approved = "FY-1"
                rec.label_fy_approved = "FY"
                rec.label_fy_plus_1_approved = "FY+1"
                rec.label_fy_plus_2_approved = "FY+2"

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        for view_type in ('list', 'form'):
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
            try:
                arch = etree.fromstring(
                    arch_str.encode('utf-8') if isinstance(arch_str, str) else arch_str
                )
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                is_list_level = bool(node.xpath("ancestor::list"))
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1)

                if not plan or plan not in company_allowed_plans:
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    if is_list_level:
                        node.set("column_invisible", "1")
                        modifiers['column_invisible'] = True
                    else:
                        node.set("invisible", "1")
                        modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set("string", plan.name or field_name.capitalize())

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                restrict = f"('id','child_of',{allowed_ids})," if allowed_ids else ""
                node.set(
                    "domain",
                    f"[{restrict}('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]"
                )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res

    @api.model
    def action_sync_from_list(self):
        """Header-button action on the summary-line list view. Resolves the
        parent statement from the active context and triggers its sync."""
        statement_id = self.env.context.get(
            'active_statement_id'
        ) or self.env.context.get('default_statement_id')
        if not statement_id:
            return False
        statement = self.env['budget.statement'].browse(statement_id)
        statement.action_sync_summary_lines()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
