import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

import logging
_logger = logging.getLogger(__name__)


class BudgetDistributionT1(models.Model):
    _name = 'budget.distribution.t1'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Budget Distribution T1'
    _order = 'id desc'

    name = fields.Char(
        string='Name',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1',
        required=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    distribution_line_ids = fields.One2many(
        'budget.distribution.t1.line',
        'distribution_id',
        string='Distribution Lines',
    )

    expenditure_line_ids = fields.One2many(
        'budget.distribution.t1.line',
        'distribution_id',
        domain=[('line_type', '=', 'expense')],
        string='Expenditure Lines',
    )

    revenue_line_ids = fields.One2many(
        'budget.distribution.t1.line',
        'distribution_id',
        domain=[('line_type', '=', 'income')],
        string='Revenue Lines',
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved')
    ], default='draft', tracking=True)

    # ── Smart button: Approved Budget ─────────────────────────────────────────────

    approved_budget_id = fields.Many2one(
        'approved.budget',
        string='Approved Budget',
        compute='_compute_approved_budget_id',
    )

    active = fields.Boolean(string="Active", default=True)

    @api.constrains('fiscal_year_id', 'segment1', 'company_id', 'active')
    def _check_unique_fiscal_year_org(self):
        if self.env.context.get('skip_distribution_duplicate_check'):
            return
        for rec in self:
            if not rec.active or not rec.fiscal_year_id or not rec.segment1:
                continue
            duplicate = self.sudo().search([
                ('id', '!=', rec.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('segment1', '=', rec.segment1.id),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    "A Budget Distribution (%(ref)s) already exists for "
                    "organization '%(org)s' and fiscal year %(fy)s.",
                    ref=duplicate.name,
                    org=rec.segment1.display_name,
                    fy=rec.fiscal_year_id.display_name,
                ))

    @api.onchange('fiscal_year_id', 'segment1')
    def _onchange_duplicate_fiscal_year_org(self):
        if not self.fiscal_year_id or not self.segment1:
            return
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1', '=', self.segment1.id),
            ('company_id', '=', (self.company_id or self.env.company).id),
        ]
        if self._origin.id:
            domain.append(('id', '!=', self._origin.id))
        duplicate = self.sudo().search(domain, limit=1)
        if duplicate:
            raise ValidationError(_(
                    "A Budget Distribution (%(ref)s) already exists for "
                    "organization '%(org)s' and fiscal year %(fy)s.",
                    ref=duplicate.name,
                    org=self.segment1.display_name,
                    fy=self.fiscal_year_id.display_name,
                ))


    def _compute_approved_budget_id(self):
        for rec in self:
            rec.approved_budget_id = self.env['approved.budget'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('state', '=', 'approved'),
            ], limit=1)

    def action_open_approved_budget(self):
        self.ensure_one()
        budget = self.approved_budget_id
        if not budget:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Approved Budget'),
                    'message': _(
                        'No approved budget found for fiscal year %s.'
                    ) % self.fiscal_year_id.display_name,
                    'type': 'warning',
                    'sticky': False,
                },
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Approved Budget'),
            'res_model': 'approved.budget',
            'res_id': budget.id,
            'view_mode': 'form',
            'context': {
                'active_segment1_id': self.segment1.id,
            },
        }

    @api.model_create_multi
    def create(self, vals_list):
        # Block creation unless the Approved Budget for the fiscal year is in
        # the 'approved' state.
        # fy_ids = {v['fiscal_year_id'] for v in vals_list if v.get('fiscal_year_id')}
        # if fy_ids:
        #     approved_fys = set(self.env['approved.budget'].search([
        #         ('fiscal_year_id', 'in', list(fy_ids)),
        #         ('state', '=', 'approved'),
        #     ]).mapped('fiscal_year_id').ids)
        #     missing = fy_ids - approved_fys
        #     if missing:
        #         fys = self.env['account.fiscal.year'].browse(list(missing))
        #         raise ValidationError(_(
        #             "The Approved Budget for fiscal year '%s' is not in the "
        #             "Approved. You cannot create a T1->T2 Distribution "
        #             "until it is approved."
        #         ) % ", ".join(fys.mapped('display_name')))

        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code(
                    'budget.distribution.t1'
                )
                vals['name'] = seq or _('New')
        return super().create(vals_list)

    _SEGMENT_FIELDS = tuple(f'segment{i}' for i in range(1, 11))

    def action_fetch_data(self):
        pass
    #     self.ensure_one()

    #     self.distribution_line_ids.unlink()

    #     statements = self.env['budget.statement'].search([
    #         ('record_type', '=', 'consolidated'),
    #         ('fiscal_year_id', '=', self.fiscal_year_id.id),
    #         ('menu_category', '=', 'state_budget_statement'),
    #     ])

    #     if not statements:
    #         return self._notify_no_data()

    #     segment_fields = [f'segment{i}' for i in range(1, 11)]
    #     line_vals = []

    #     allowed_segments = self.env['account.analytic.account']
    #     if self.segment1:
    #         allowed_segments = self.env[
    #             'account.analytic.account'
    #         ].search([
    #             ('id', 'child_of', self.segment1.id)
    #         ])

    #     for statement in statements:

    #         line_sets = [
    #             statement.revenue_line_ids,
    #             statement.recurrent_expenditure_line_ids,
    #             statement.capital_expenditure_line_ids,
    #             statement.extra_budgetary_fund_line_ids,
    #         ]

    #         for lines in line_sets:
    #             for line in lines:

    #                 if not line.segment1 or not line.account_id:
    #                     continue

    #                 if (
    #                     self.segment1
    #                     and line.segment1 not in allowed_segments
    #                 ):
    #                     continue

    #                 analytic_domain = [
    #                     ('move_line_id', '!=', False),
    #                     ('before_budget_approval', '=', True),
    #                     ('move_line_id.account_id', '=', line.account_id.id),
    #                 ]

    #                 for field_name in segment_fields:
    #                     segment = line[field_name]

    #                     if segment:
    #                         analytic_domain.append(
    #                             (
    #                                 f'move_line_id.move_id.{field_name}',
    #                                 '=',
    #                                 segment.id,
    #                             )
    #                         )

    #                 analytic_items = self.env[
    #                     'account.analytic.line'
    #                 ].search(analytic_domain)

    #                 advance_spent = abs(
    #                     sum(analytic_items.mapped('amount'))
    #                 )

    #                 vals = {
    #                     'distribution_id': self.id,
    #                     'account_id': line.account_id.id,
    #                     'budget_ceiling_type_id':
    #                         line.budget_ceiling_type_id.id,
    #                     'planned_amount':
    #                         line.fy_approved or 0.0,
    #                     'advance_spent':
    #                         advance_spent,
    #                     'approved_budget': 0.0,
    #                 }

    #                 for field_name in segment_fields:
    #                     seg = line[field_name]
    #                     vals[field_name] = seg.id if seg else False

    #                 line_vals.append(vals)

    #     if not line_vals:
    #         return self._notify_no_data()

    #     self.env['budget.distribution.t1.line'].create(line_vals)

    def action_fetch_revenue_data(self):
        self.ensure_one()

        self.revenue_line_ids.unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
            ('state', '=', 'approved'),
            ('active', '=', True),

        ])
        print("---------------------statements------------------------", statements)

        if not statements:
            return self._notify_no_data()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        allowed_segments = self.env['account.analytic.account']
        if self.segment1:
            allowed_segments = self.env[
                'account.analytic.account'
            ].search([
                ('id', 'child_of', self.segment1.id)
            ])

        line_vals = []

        for statement in statements:
            line_sets = [
                statement.revenue_line_ids,
                statement.capital_expenditure_line_ids,
                statement.extra_budgetary_fund_line_ids,
            ]

            for lines in line_sets:
                for line in lines:

                    if not line.segment1 or not line.account_id:
                        continue

                    if (
                        self.segment1
                        and line.segment1 not in allowed_segments
                    ):
                        continue

                    chapter_type = (
                        line.account_id.with_context(
                            show_parent_account=True
                        ).account_chapter_id.chapter_type)

                    print("------------------chapter_type--------------", chapter_type)

                    if chapter_type not in ['income', 'debt_receipt']:
                        continue

                    

                    # analytic_domain = [
                    #     ('move_line_id', '!=', False),
                    #     ('before_budget_approval', '=', True),
                    #     ('general_account_id', '=', line.account_id.id),
                    #     ('amount', '<', 0),
                    #     ('date', '>=', self.fiscal_year_id.date_from),
                    #     ('date', '<=', self.fiscal_year_id.date_to),
                    # ]

                    # for field_name in segment_fields:
                    #     segment = line[field_name]

                    #     if segment:
                    #         analytic_domain.append(
                    #             (
                    #                 f'move_line_id.move_id.{field_name}',
                    #                 '=',
                    #                 segment.id,
                    #             )
                    #         )

                    # analytic_items = self.env[
                    #     'account.analytic.line'
                    # ].search(analytic_domain)

                    # advance_spent = sum(abs(amount) for amount in analytic_items.mapped('amount'))

                    vals = {
                        'distribution_id': self.id,
                        'line_type': 'income',
                        'account_id': line.account_id.id,
                        'sub_group_id': line.account_id.account_chapter_id.id,
                        'budget_ceiling_type_id':
                            line.budget_ceiling_type_id.id,
                        'planned_amount':
                            line.fy_approved or 0.0,
                        # 'advance_spent':advance_spent,
                        'approved_budget': 0.0,
                    }

                    for field_name in segment_fields:
                        vals[field_name] = (
                            line[field_name].id
                            if line[field_name]
                            else False
                        )

                    line_vals.append(vals)

        if not line_vals:
            return self._notify_no_data()

        self.env['budget.distribution.t1.line'].create(
            line_vals
        )

    def action_fetch_expenditure_data(self):
        self.ensure_one()

        self.expenditure_line_ids.unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ])
        print("---------------------statements------------------------", statements)

        if not statements:
            return self._notify_no_data()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        allowed_segments = self.env['account.analytic.account']
        if self.segment1:
            allowed_segments = self.env[
                'account.analytic.account'
            ].search([
                ('id', 'child_of', self.segment1.id)
            ])

        line_vals = []

        for statement in statements:

            line_sets = [
                statement.recurrent_expenditure_line_ids,
                statement.capital_expenditure_line_ids,
                statement.extra_budgetary_fund_line_ids,
            ]

            for lines in line_sets:
                for line in lines:

                    if not line.segment1 or not line.account_id:
                        continue

                    if (
                        self.segment1
                        and line.segment1 not in allowed_segments
                    ):
                        continue

                    chapter_type = (
                    line.account_id.with_context(
                        show_parent_account=True
                    ).account_chapter_id.chapter_type
                                    )

                    if chapter_type not in ['expense','debt_payment']:
                        continue


                    analytic_domain = [
                        ('move_line_id', '!=', False),
                        ('before_budget_approval', '=', True),
                        ('general_account_id', '=', line.account_id.id),
                        ('amount', '<', 0),
                        ('date', '>=', self.fiscal_year_id.date_from),
                        ('date', '<=', self.fiscal_year_id.date_to),
                    ]

                    for field_name in segment_fields:
                        segment = line[field_name]

                        if segment:
                            analytic_domain.append(
                                (
                                    f'move_line_id.move_id.{field_name}',
                                    '=',
                                    segment.id,
                                )
                            )

                    analytic_items = self.env[
                        'account.analytic.line'
                    ].search(analytic_domain)
                    advance_spent = sum(abs(amount) for amount in analytic_items.mapped('amount'))

                    vals = {
                        'distribution_id': self.id,
                        'line_type': 'expense',
                        'account_id': line.account_id.id,
                        'sub_group_id': line.account_id.account_chapter_id.id,
                        'budget_ceiling_type_id':
                            line.budget_ceiling_type_id.id,
                        'planned_amount':
                            line.fy_approved or 0.0,
                        'advance_spent':
                            advance_spent,
                        'approved_budget': 0.0,
                    }

                    for field_name in segment_fields:
                        vals[field_name] = (
                            line[field_name].id
                            if line[field_name]
                            else False
                        )

                    line_vals.append(vals)

        if not line_vals:
            return self._notify_no_data()

        self.env['budget.distribution.t1.line'].create(
            line_vals
        )


    def _notify_no_data(self):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('No Data Fetched'),
                'message': _(
                    'No approved budget revenue or expenditure lines were '
                    'found for the selected fiscal year and organization.'
                ),
                'type': 'warning',
                'sticky': False,
            },
        }

    # Mirrors advance.budget.get_views: dynamically filters segment columns in
    # the embedded line list based on the company's allowed analytic plans, and
    # sets a per-user allowed-domain on each visible segment field. The line's
    # Segment 1 is left with its parent-based domain (defined in the view) so
    # that only the header Segment 1 and its children can be selected.
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        for view_type in ('form', 'list'):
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

            line_segment1_nodes = set()
            if view_type == 'form':
                line_segment1_nodes = set(arch.xpath(
                    "//field[@name='revenue_line_ids' or "
                    "@name='expenditure_line_ids' or "
                    "@name='distribution_line_ids']"
                    "//field[@name='segment1']"
                ))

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
                    node.set('column_invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set('string', plan.name or field_name.capitalize())

                if view_type == 'form' and node in line_segment1_nodes:
                    node.set(
                        'domain',
                        "[('id', 'child_of', parent.segment1),"
                        "('block_entries', '=', False)]",
                    )
                    continue

                if view_type == 'form' and field_name == 'segment1':
                    allowed_ids = user.allowed_segment1_ids.ids
                    if allowed_ids:
                        node.set(
                            'domain',
                            f"[('tier_type_id.tier', '=', 1),"
                            f"('id', 'in', {allowed_ids})]",
                        )
                    else:
                        node.set('domain', "[('tier_type_id.tier', '=', 1)]")
                    continue

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account']
                )
                allowed_ids = allowed_values.ids

                if allowed_ids:
                    restrict = f"('id','child_of',{allowed_ids}),"
                    org_restrict = ""
                else:
                    restrict = ""
                    org_restrict = f"('plan_id','=',{plan.id}),"

                node.set(
                    'domain',
                    f"[{restrict}{org_restrict}('block_entries','=',False)]",
                )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    
    def _distribute_approved_amount(self, lines):
        segment_fields = [f'segment{i}' for i in range(1, 11)]

        self = self.with_context(show_parent_account=True)

        approved_budget = self.env['approved.budget'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state', '=', 'approved'),
        ], limit=1)

        if not approved_budget:
            raise ValidationError(_(
                "The Approved Budget for fiscal year '%s' has not been approved yet."
            ) % self.fiscal_year_id.display_name)

        summary_lines = approved_budget.approved_budget_summary_line_ids.sudo()

        for line in lines:

            if not line.segment1:
                continue

            tier1 = self._get_tier1_segment(line.segment1)
            if not tier1:
                continue

            source_of_fund = False
            for field_name in segment_fields:
                seg = line[field_name]
                if seg and seg.plan_id and seg.plan_id.source_of_fund:
                    source_of_fund = seg
                    break

            # sub group of the distribution line's account (same dimension as summary)
            sub_group = line.account_id.sudo().with_context(
                show_parent_account=True
            ).account_chapter_id
            sg_id = sub_group.id if sub_group else False

            summary_line = summary_lines.filtered(
                lambda s:
                    s.segment1
                    and s.segment1.id == tier1.id
                    and s.budget_ceiling_type_id.id
                    == line.budget_ceiling_type_id.id
                    and s.sub_group_id.id == sg_id
                    and (
                        not source_of_fund
                        or any(
                            getattr(s, f).id == source_of_fund.id
                            for f in segment_fields
                        )
                    )
            )[:1]

            if not summary_line:
                continue

            if not summary_line.planned_amount:
                continue

            ratio = (line.planned_amount or 0.0) / summary_line.planned_amount
            total_distributed = ratio * (summary_line.approved_amount or 0.0)

            line.write({
                'budget_percentage': ratio * 100,
                'summary_line_id': summary_line.id,
                'approved_budget': total_distributed,
                'distributed_amount': total_distributed,
            })


    def action_distribute_revenue_amount(self):
        self.ensure_one()

        self._distribute_approved_amount(
            self.revenue_line_ids
        )

    def action_distribute_expenditure_amount(self):
        self.ensure_one()

        self._distribute_approved_amount(
            self.expenditure_line_ids
        )


    def _get_tier1_segment(self, segment):
        while segment:

            if (
                segment.tier_type_id
                and segment.tier_type_id.tier == '1'
            ):
                return segment

            segment = segment.parent_id

        return False

class BudgetDistributionT1Line(models.Model):
    _name = 'budget.distribution.t1.line'
    _description = 'Budget Distribution T1 Line'

    distribution_id = fields.Many2one(
        'budget.distribution.t1',
        string='Budget Distribution T1',
        ondelete='cascade',
        
    )
    company_id = fields.Many2one(
        related='distribution_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='distribution_id.currency_id',
        store=True,
        readonly=True,
    )

    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string='Ceiling Type',
    )
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')

    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True},
    )
    planned_amount = fields.Monetary(
        string='Planned Amount',
        currency_field='currency_id',
    )
    advance_spent = fields.Monetary(
        string='Advance Spent',
        currency_field='currency_id',
    )
    approved_budget = fields.Monetary(
        string='Approved Budget',
        currency_field='currency_id',
    )
    distributed_amount = fields.Monetary(
        string='Distributed Amount',
        currency_field='currency_id',
    )
    approved_distribution = fields.Monetary(
        string='Approved Distribution',
        currency_field='currency_id',
        compute='_compute_approved_distribution',
        store=True,
    )

    budget_percentage = fields.Float(
        string='Budget Percentage',
        required=True,
        default=0.0,
    )
    summary_line_id = fields.Many2one('approved.budget.line', string='Summary Line')
    sub_group_id = fields.Many2one('account.chapter', string='Sub Group')
    line_type = fields.Selection([
        ('income', 'Revenue'),
        ('expense', 'Expenditure'),
    ],string="Type")

    @api.depends('distributed_amount', 'advance_spent')
    def _compute_approved_distribution(self):
        for line in self:
            if line.distributed_amount != 0:
                line.approved_distribution = (
                    line.distributed_amount - line.advance_spent
                )


    # @api.constrains('approved_distribution', 'summary_line_id')
    # def _check_approved_distribution(self):
    #     for line in self:
    #         if not line.summary_line_id or not line.distribution_id:
    #             continue

    #         lines = line.distribution_id.distribution_line_ids.filtered(
    #             lambda l: l.summary_line_id.id == line.summary_line_id.id
    #         )

    #         total_distribution = sum(
    #             lines.mapped('approved_distribution')
    #         )

    #         approved_amount = (
    #             line.summary_line_id.approved_amount or 0.0
    #         )

    #         if total_distribution > approved_amount:
    #             raise ValidationError(_(
    #                 "The total Approved Distribution for summary line '%s' "
    #                 "cannot exceed the Approved Amount.\n\n"
    #                 "Approved Amount: %.2f\n"
    #                 "Distributed Amount: %.2f"
    #             ) % (
    #                 line.summary_line_id.display_name,
    #                 approved_amount,
    #                 total_distribution,
    #             ))
