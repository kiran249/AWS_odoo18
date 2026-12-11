import json
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from lxml import etree
import calendar
from collections import defaultdict


class NationalConsolidatedCashPlan(models.Model):
    _name = 'national.consolidated.cash.plan'
    _description = 'National Consolidated Cash Plan'
    _inherit = ['mail.thread']
    _order = 'name desc'

    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        tracking=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
        domain="[('state', '=', 'open')]",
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
    ], string='Status', default='draft', tracking=True)

    plan_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
        ('combined',     'Combined'),
    ], string='Plan Type', required=True, tracking=True)

    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', default="tier1", tracking=True)

    summary_line_ids = fields.One2many(
        'national.consolidated.cash.plan.line',
        'national_consolidated_plan_id',
        string='Summary Lines',
        domain=[('line_type', '=', 'summary')],
    )
    revenue_line_ids = fields.One2many(
        'national.consolidated.cash.plan.line',
        'national_consolidated_plan_id',
        string='Revenue Lines',
        domain=[('line_type', '=', 'revenue')],
    )

    expense_line_ids = fields.One2many(
        'national.consolidated.cash.plan.line',
        'national_consolidated_plan_id',
        string='Expense Lines',
        domain=[('line_type', '=', 'expenditure')],
    )

    quarter_groups_json = fields.Char(
        compute='_compute_quarter_groups_json',
        store=False,
    )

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
    )

    @api.depends('company_id')
    def _compute_left_col_count(self):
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
            # Handle (1) + Segments + Account (1) + Approved Budget (1)
            rec.left_col_count = 3 + visible_segments


    # One active plan per Fiscal Year, Plan Type and Tier. Archived plans
    # (old revisions) are not counted, so a revision can be created.
    @api.constrains('company_id', 'fiscal_year_id', 'plan_type', 'tier', 'active')
    def _check_unique_national_consolidated_plan(self):
        for rec in self.filtered('active'):
            if self.search_count([
                ('id', '!=', rec.id),
                ('company_id', '=', rec.company_id.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('plan_type', '=', rec.plan_type),
                ('tier', '=', rec.tier),
            ], limit=1):
                raise ValidationError(_(
                    'A National Consolidated Cash Plan for this Fiscal Year, '
                    'Plan Type already exists.'
                ))
 
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                plan_type = vals.get('plan_type', 'expenditure')
                seq_code = f'national.consolidated.cash.plan.{plan_type}'
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(seq_code) or 'New'
                )
        return super().create(vals_list)


    def unlink(self):
        if any(rec.state == 'approved' for rec in self):
            raise ValidationError(_(
                "Approved National Consolidated Cash Plans cannot be deleted. "
            ))
        return super().unlink()
    

    def _prepare_line_vals(self, line, line_type=None):
        vals = {
            'national_consolidated_plan_id': self.id,

            'account_id': line.account_id.id,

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

            'approved_budget': line.approved_budget,

            'source_segment1_ids': [(6, 0, [line.segment1.id])],
        }

        if line_type:
            vals['line_type'] = line_type

        for i in range(1, 13):
            vals[f'month_{i:02d}'] = getattr(
                line,
                f'month_{i:02d}'
            )

        return vals
    
    def _copy_revenue_lines(self, source_plans):
        Line = self.env['national.consolidated.cash.plan.line']

        self.revenue_line_ids.filtered(
            lambda l: l.line_type == 'revenue'
        ).unlink()

        vals_list = []

        for line in source_plans.mapped('line_ids'):
            vals_list.append(
                self._prepare_line_vals(
                    line,
                    line_type='revenue'
                )
            )

        if vals_list:
            Line.create(vals_list)

        return len(vals_list)
    
    def _copy_expenditure_lines(self, source_plans):
        Line = self.env['national.consolidated.cash.plan.line']

        self.expense_line_ids.filtered(
            lambda l: l.line_type == 'expenditure'
        ).unlink()

        vals_list = []

        for line in source_plans.mapped('line_ids'):
            vals_list.append(
                self._prepare_line_vals(
                    line,
                    line_type='expenditure'
                )
            )

        if vals_list:
            Line.create(vals_list)

        return len(vals_list)
    
    
    def _generate_summary_lines(self):
        Line = self.env['national.consolidated.cash.plan.line']

        # clear any previously generated summary rows before rebuilding
        self.summary_line_ids.unlink()

        revenue_lines = self.revenue_line_ids
        expense_lines = self.expense_line_ids

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        month_fields = [f'month_{i:02d}' for i in range(1, 13)]

        def make_key(line):
            return tuple(line[f].id for f in segment_fields)

        data = defaultdict(lambda: {
            'revenue_budget': 0.0,
            'expense_budget': 0.0,
            'revenue_months': [0.0] * 12,
            'expense_months': [0.0] * 12,
            'source_ids': set(),
        })

        for line in revenue_lines:
            d = data[make_key(line)]
            d['revenue_budget'] += line.approved_budget
            for idx, mf in enumerate(month_fields):
                d['revenue_months'][idx] += line[mf]
            d['source_ids'].update(line.source_segment1_ids.ids)

        for line in expense_lines:
            d = data[make_key(line)]
            d['expense_budget'] += line.approved_budget
            for idx, mf in enumerate(month_fields):
                d['expense_months'][idx] += line[mf]
            d['source_ids'].update(line.source_segment1_ids.ids)

        vals_list = []
        for key, d in data.items():
            vals = {
                'national_consolidated_plan_id': self.id,
                'line_type': 'summary',
                'approved_budget': abs(d['revenue_budget'] - d['expense_budget']),
                'source_segment1_ids': [(6, 0, list(d['source_ids']))],
            }
            for idx, f in enumerate(segment_fields):
                vals[f] = key[idx] or False
            for idx, mf in enumerate(month_fields):
                vals[mf] = abs(d['revenue_months'][idx] - d['expense_months'][idx])
            vals_list.append(vals)

        if vals_list:
            Line.create(vals_list)
        
    def _copy_lines_from_plans(self, source_plans):
        """
        Wipe existing consolidated lines and rebuild from source_plans.
 
        :param source_plans: annual.cash.plan recordset
                             (always pass plan records, never line records)
        Each source line is copied as-is — no aggregation, no merging.
        Returns the count of lines created.
        """
        self.line_ids.unlink()
 
        lines_to_create = []
        for line in source_plans.mapped('line_ids'):
            vals = {
                'national_consolidated_plan_id': self.id,
                'account_id':           line.account_id.id,
                'segment1':             line.segment1.id,
                'segment2':             line.segment2.id,
                'segment3':             line.segment3.id,
                'segment4':             line.segment4.id,
                'segment5':             line.segment5.id,
                'segment6':             line.segment6.id,
                'segment7':             line.segment7.id,
                'segment8':             line.segment8.id,
                'segment9':             line.segment9.id,
                'segment10':            line.segment10.id,
                'approved_budget':      line.approved_budget,
                'source_segment1_ids':  [(6, 0, [line.segment1.id])],
            }
            for i in range(1, 13):
                vals[f'month_{i:02d}'] = getattr(line, f'month_{i:02d}')
            lines_to_create.append(vals)
 
        if lines_to_create:
            self.env['national.consolidated.cash.plan.line'].create(lines_to_create)
 
        return len(lines_to_create)
 
 
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
 
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
 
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
 
                analytic_plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )
 
                # Hide columns for plans not enabled for this company
                if not analytic_plan or analytic_plan not in company_allowed_plans:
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
 
                # Rename column header to the plan's actual name
                node.set('string', analytic_plan.name or field_name.capitalize())
                # No domain manipulation — lines are fully readonly display data
 
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
 
        return res

    
    
    def consolidate_all_data(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(
                _("Please set a Fiscal Year before consolidating.")
            )

        if self.plan_type == 'combined':
            type_domain = [
                ('plan_type', 'in', ['revenue', 'expenditure'])
            ]
        else:
            type_domain = [
                ('plan_type', '=', self.plan_type)
            ]

        source_plans = self.env['annual.cash.plan'].search([
            ('company_id', '=', self.company_id.id),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state', '=', 'approved'),
            # Tier I ministries and their Tier II organisations (a Tier I plan
            # only holds the ministry's own share of the budget), plus the
            # Public Debt plans, which have no tier. Salary & Allowance lines
            # are part of the expenditure plans. No overlap: normal plans
            # leave out debt organisations' lines.
            '|', ('tier', 'in', ('tier1', 'tier2')), ('is_debt_plan', '=', True),
        ] + type_domain)

        if not source_plans:
            plan_type_label = (
                'Revenue & Expenditure'
                if self.plan_type == 'combined'
                else dict(
                    self._fields['plan_type'].selection
                ).get(
                    self.plan_type,
                    self.plan_type
                )
            )

            raise ValidationError(_(
                "No approved Tier 1, Tier 2 or Public Debt Annual Cash Plans found "
                "for Fiscal Year '%s' and Plan Type '%s'."
            ) % (
                self.fiscal_year_id.name,
                plan_type_label,
            ))

        Line = self.env['national.consolidated.cash.plan.line']

        # clear existing generated lines
        Line.search([
            ('national_consolidated_plan_id', '=', self.id)
        ]).unlink()

        if self.plan_type == 'revenue':

            vals_list = []

            for line in source_plans.mapped('line_ids'):
                vals_list.append(
                    self._prepare_line_vals(
                        line,
                        line_type='revenue'
                    )
                )

            if vals_list:
                Line.create(vals_list)

        elif self.plan_type == 'expenditure':

            vals_list = []

            for line in source_plans.mapped('line_ids'):
                vals_list.append(
                    self._prepare_line_vals(
                        line,
                        line_type='expenditure'
                    )
                )

            if vals_list:
                Line.create(vals_list)

        else:

            revenue_plans = source_plans.filtered(
                lambda p: p.plan_type == 'revenue'
            )

            expense_plans = source_plans.filtered(
                lambda p: p.plan_type == 'expenditure'
            )

            self._copy_revenue_lines(revenue_plans)
            self._copy_expenditure_lines(expense_plans)
            self._generate_summary_lines()

        return True

class NationalConsolidatedCashPlanLine(models.Model):
    _name = 'national.consolidated.cash.plan.line'
    _description = 'National Consolidated Cash Plan Line'
    _order = 'sequence, id'

    national_consolidated_plan_id = fields.Many2one(
        'national.consolidated.cash.plan',
        string='National Consolidated Plan',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='national_consolidated_plan_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        related='national_consolidated_plan_id.fiscal_year_id',
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)


    source_segment1_ids = fields.Many2many(
        'account.analytic.account',
        'national_consolidated_line_source_seg1_rel',
        'line_id',
        'segment1_id',
        string='Source Organisations',
        readonly=True,
        help="The T1 ministry and/or T2 child organisations whose annual "
             "plan lines were summed to produce this consolidated row.",
    )
    source_count = fields.Integer(
        string='# Orgs',
        compute='_compute_source_count',
        store=True,
        help='Shows how many organisations are included in this consolidated line.',
    )


    account_id = fields.Many2one(
        'account.account',
        string='Account',
        domain="[('company_ids', 'in', [company_id])]",
        context={'show_parent_account': True},
    )

    budget_head_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_budget_head_id',
        store=True,
        readonly=True,
        index=True,
        help='Sub Group of the account. Cash is released per organisation and '
             'sub group.',
    )

    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_budget_head_id(self):
        # Read under sudo with show_parent_account, as annual.cash.plan.line
        # does for its Sub Group: plan accounts may be parent / restricted ones.
        for line in self:
            line.budget_head_id = line.account_id.sudo().with_context(
                show_parent_account=True).account_chapter_id


    segment1  = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2  = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3  = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4  = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5  = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6  = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7  = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8  = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9  = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')


    approved_budget = fields.Monetary(string='Approved Budget', readonly=True,help='Total budget approved for this account and organisation.')

    month_01 = fields.Monetary(string='Month 1',  readonly=True)
    month_02 = fields.Monetary(string='Month 2',  readonly=True)
    month_03 = fields.Monetary(string='Month 3',  readonly=True)
    month_04 = fields.Monetary(string='Month 4',  readonly=True)
    month_05 = fields.Monetary(string='Month 5',  readonly=True)
    month_06 = fields.Monetary(string='Month 6',  readonly=True)
    month_07 = fields.Monetary(string='Month 7',  readonly=True)
    month_08 = fields.Monetary(string='Month 8',  readonly=True)
    month_09 = fields.Monetary(string='Month 9',  readonly=True)
    month_10 = fields.Monetary(string='Month 10', readonly=True)
    month_11 = fields.Monetary(string='Month 11', readonly=True)
    month_12 = fields.Monetary(string='Month 12', readonly=True)


    month_label_01 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_02 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_03 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_04 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_05 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_06 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_07 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_08 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_09 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_10 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_11 = fields.Char(compute='_compute_month_labels', store=False)
    month_label_12 = fields.Char(compute='_compute_month_labels', store=False)


    total_months = fields.Monetary(
        string='Total',
        compute='_compute_total_months',
        store=True,
        help='Total planned cash amount across all twelve months of the fiscal year.',
    )

    # ─────────────────────────────────────────────
    # Quarter totals (fiscal-year quarters: months 1-3, 4-6, 7-9, 10-12)
    # ─────────────────────────────────────────────
    quarter_1_total = fields.Monetary(
        string='Q1 Total', compute='_compute_quarter_totals',
        help='Month 1 + Month 2 + Month 3 of the fiscal year.')
    quarter_2_total = fields.Monetary(
        string='Q2 Total', compute='_compute_quarter_totals',
        help='Month 4 + Month 5 + Month 6 of the fiscal year.')
    quarter_3_total = fields.Monetary(
        string='Q3 Total', compute='_compute_quarter_totals',
        help='Month 7 + Month 8 + Month 9 of the fiscal year.')
    quarter_4_total = fields.Monetary(
        string='Q4 Total', compute='_compute_quarter_totals',
        help='Month 10 + Month 11 + Month 12 of the fiscal year.')

    line_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
        ('summary', 'Summary'),
    ], readonly=True)

    # ─────────────────────────────────────────────
    # Computes
    # ─────────────────────────────────────────────
    @api.depends('source_segment1_ids')
    def _compute_source_count(self):
        for rec in self:
            rec.source_count = len(rec.source_segment1_ids)

    @api.depends('national_consolidated_plan_id.fiscal_year_id')
    def _compute_month_labels(self):
        for rec in self:
            fy = rec.national_consolidated_plan_id.fiscal_year_id
            if fy and fy.date_from:
                start = fy.date_from
                labels = []
                for i in range(12):
                    month_num = ((start.month - 1 + i) % 12) + 1
                    year_offset = (start.month - 1 + i) // 12
                    labels.append(
                        #f"{calendar.month_abbr[month_num]} {start.year + year_offset}"
                        f"{calendar.month_abbr[month_num]}"
                    )
            else:
                labels = [f"Month {i + 1}" for i in range(12)]
            for idx, label in enumerate(labels, 1):
                setattr(rec, f'month_label_{idx:02d}', label)

    @api.depends(
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _compute_total_months(self):
        for rec in self:
            rec.total_months = sum(
                getattr(rec, f'month_{i:02d}') for i in range(1, 13)
            )

    @api.depends(
        'month_01', 'month_02', 'month_03', 'month_04',
        'month_05', 'month_06', 'month_07', 'month_08',
        'month_09', 'month_10', 'month_11', 'month_12',
    )
    def _compute_quarter_totals(self):
        for rec in self:
            for q in range(1, 5):
                setattr(rec, f'quarter_{q}_total', sum(
                    getattr(rec, f'month_{i:02d}') for i in range(q * 3 - 2, q * 3 + 1)
                ))
