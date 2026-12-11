import json
import calendar
from odoo import api, fields, models
from lxml import etree


class ConsolidatedCashPlanLine(models.Model):
    _name = 'consolidated.cash.plan.line'
    _description = 'Consolidated Cash Plan Line'
    _order = 'sequence, id'

    consolidated_plan_id = fields.Many2one(
        'consolidated.cash.plan',
        string='Consolidated Plan',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='consolidated_plan_id.company_id',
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
        related='consolidated_plan_id.fiscal_year_id',
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)


    source_segment1_ids = fields.Many2many(
        'account.analytic.account',
        'consolidated_line_source_seg1_rel',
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
        help='Number of organisations that contributed to this consolidated line.',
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


    approved_budget = fields.Monetary(string='Approved Budget', readonly=True,help='The total budget approved for this consolidated plan line.')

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
        help='Total consolidated cash amount planned across all twelve months '
         'of the fiscal year.',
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

    # ─────────────────────────────────────────────
    # Computes
    # ─────────────────────────────────────────────
    @api.depends('source_segment1_ids')
    def _compute_source_count(self):
        for rec in self:
            rec.source_count = len(rec.source_segment1_ids)

    @api.depends('consolidated_plan_id.fiscal_year_id')
    def _compute_month_labels(self):
        for rec in self:
            fy = rec.consolidated_plan_id.fiscal_year_id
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

    # ─────────────────────────────────────────────
    # get_views: dynamic segment visibility, labels,
    # and domains for the o2m line list/form.
    # ─────────────────────────────────────────────
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        ctx_tier = self.env.context.get('default_tier') or ''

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
                if not field_name:
                    continue

                if not field_name.startswith('segment'):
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
                    domain_parts = [
                        "('block_entries','=',False)",
                        "('plan_id.segments','=','segment1')",
                    ]
                    if ctx_tier == 'tier1':
                        domain_parts.append("('tier_type_id.tier','=','1')")
                    elif ctx_tier == 'tier2':
                        domain_parts.append("('tier_type_id.tier','=','2')")
                    node.set('domain', '[' + ','.join(domain_parts) + ']')
                else:
                    allowed_field = f'allowed_{field_name}_ids'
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

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res