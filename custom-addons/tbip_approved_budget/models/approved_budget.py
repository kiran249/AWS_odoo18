import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AdvanceBudget(models.Model):
    _name = 'approved.budget'
    _description = 'Approved Budget'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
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
    
    approved_budget_revenue_line_ids = fields.One2many(
        'approved.budget.line',
        'approved_budget_id',
        domain=[('budget_type', '=', 'revenue')],
        string='Approved Budget Revenue Lines',
    )

    approved_budget_expenditure_line_ids = fields.One2many(
        'approved.budget.line',
        'approved_budget_id',
        domain=[('budget_type', '=', 'expenditure')],
        string='Approved Budget Expenditure Lines',
    )

    approved_budget_summary_line_ids = fields.One2many(
        'approved.budget.line',
        'approved_budget_id',
        domain=[('budget_type', '=', 'summary')],
        string='Summary Lines',
    )
    state = fields.Selection([('draft', 'Draft'),
                               ('pending_approval', 'Pending Approval'),
                               ('approved', 'Approved')
                               ], default='draft', tracking=True)



    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code('approved.budget')
                vals['name'] = seq or _('New')
        return super().create(vals_list)


    def action_fetch_data(self):
        pass

    def action_fetch_revenue_data(self):
        self.ensure_one()

        self.approved_budget_revenue_line_ids.unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
        ])

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        revenue_vals = []

        for statement in statements:
            for line in statement.revenue_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                analytic_domain = [
                        ('move_line_id', '!=', False),
                        ('before_budget_approval', '=', True),
                    ]

                for field_name in segment_fields:
                    segment = line[field_name]
                    if segment:
                        analytic_domain.append(
                            (f'move_line_id.move_id.{field_name}', '=', segment.id)
                        )

                analytic_items = self.env['account.analytic.line'].search(analytic_domain)
                payment_amount = sum(analytic_items.mapped('amount'))

                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'revenue',
                    'planned_amount': line.fy_approved or 0.0,
                    'advance_amt': abs(payment_amount),
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                revenue_vals.append(vals)

            if revenue_vals:
                self.env['approved.budget.line'].create(revenue_vals)


    def action_fetch_expenditure_data(self):
        self.ensure_one()

        self.approved_budget_expenditure_line_ids.unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
        ])

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        expenditure_vals = []

        for statement in statements:

            for line in statement.recurrent_expenditure_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'expenditure',
                    'planned_amount': line.fy_approved or 0.0,
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                expenditure_vals.append(vals)

            for line in statement.capital_expenditure_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'expenditure',
                    'planned_amount': line.fy_approved or 0.0,
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                expenditure_vals.append(vals)

            for line in statement.extra_budgetary_fund_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'expenditure',
                    'planned_amount': line.fy_approved or 0.0,
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                expenditure_vals.append(vals)

        if expenditure_vals:
            self.env['approved.budget.line'].create(expenditure_vals)

    def action_distribute_revenue_approved_amount(self):
        self.ensure_one()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        for line in self.approved_budget_revenue_line_ids:

            tier1 = self._get_tier1_segment(line.segment1)

            if not tier1:
                continue

            source_of_fund = False

            for field_name in segment_fields:
                seg = line[field_name]

                if (
                    seg
                    and seg.plan_id
                    and seg.plan_id.source_of_fund
                ):
                    source_of_fund = seg
                    break

            summary_line = self.approved_budget_summary_line_ids.filtered(
                lambda s:
                    s.segment1.id == tier1.id
                    and s.budget_ceiling_type_id.id == line.budget_ceiling_type_id.id
                    and (
                        source_of_fund
                        and any(
                            getattr(s, f).id == source_of_fund.id
                            for f in segment_fields
                        )
                    )
            )[:1]

            if not summary_line:
                continue

            if not summary_line.planned_amount:
                continue

            ratio = (
                (line.planned_amount or 0.0)
                / summary_line.planned_amount
            )
            line.budget_percentage = ratio * 100

            line.approved_amount = (
                ratio * (summary_line.approved_amount or 0.0)
            )

    def action_distribute_expenditure_approved_amount(self):
        self.ensure_one()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        for line in self.approved_budget_expenditure_line_ids:

            tier1 = self._get_tier1_segment(line.segment1)

            if not tier1:
                continue

            source_of_fund = False

            for field_name in segment_fields:
                seg = line[field_name]

                if (
                    seg
                    and seg.plan_id
                    and seg.plan_id.source_of_fund
                ):
                    source_of_fund = seg
                    break

            summary_line = self.approved_budget_summary_line_ids.filtered(
                lambda s:
                    s.segment1.id == tier1.id
                    and s.budget_ceiling_type_id.id == line.budget_ceiling_type_id.id
                    and (
                        source_of_fund
                        and any(
                            getattr(s, f).id == source_of_fund.id
                            for f in segment_fields
                        )
                    )
            )[:1]

            if not summary_line:
                continue

            if not summary_line.planned_amount:
                continue

            ratio = (
                (line.planned_amount or 0.0)
                / summary_line.planned_amount
            )

            line.budget_percentage = ratio * 100

            line.approved_amount = (
                ratio * (summary_line.approved_amount or 0.0)
            )


    def _get_tier1_segment(self, segment):
        """Return Tier 1 parent for a segment."""
        while segment:
            if (
                segment.tier_type_id
                and segment.tier_type_id.tier == '1'
            ):
                return segment

            segment = segment.parent_id

        return False


    def action_fetch_summary_data(self):
        self.ensure_one()

        summary_lines = self.approved_budget_summary_line_ids
        if summary_lines:
            summary_lines.unlink()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        groups = {}

        all_lines = (
            self.approved_budget_revenue_line_ids |
            self.approved_budget_expenditure_line_ids
        )
        if not all_lines:
            raise ValidationError(_("No revenue or expenditure lines found to summarize."))

        for line in all_lines:

            if not line.segment1:
                continue

            tier1 = self._get_tier1_segment(line.segment1)
            print("-tier1------------",tier1)

            if not tier1:
                continue

            source_of_fund = False
            source_of_fund_field = False

            for field_name in segment_fields:
                print("-----------------field_name------------",field_name)
                seg = line[field_name]
                print("-----------------seg------------",seg)
                if (
                    seg
                    and seg.plan_id
                    and seg.plan_id.source_of_fund
                ):
                    source_of_fund = seg
                    source_of_fund_field = field_name
                    break

            key = (
                tier1.id,
                line.budget_ceiling_type_id.id,
                source_of_fund.id if source_of_fund else False,
            )

            if key not in groups:
                groups[key] = {
                    'planned_amount': 0.0,
                    'source_of_fund_field': source_of_fund_field,
                }

            groups[key]['planned_amount'] += (
                line.planned_amount or 0.0
            )

        summary_vals = []

        for (
            tier1_id,
            ceiling_type_id,
            source_of_fund_id
        ), values in groups.items():

            vals = {
                'approved_budget_id': self.id,
                'budget_type': 'summary',
                'segment1': tier1_id,
                'budget_ceiling_type_id': ceiling_type_id,
                'planned_amount': values['planned_amount'],
            }

            source_field = values.get(
                'source_of_fund_field'
            )

            if source_field and source_of_fund_id:
                vals[source_field] = source_of_fund_id

            summary_vals.append(vals)

        if summary_vals:
            self.env['approved.budget.line'].create(summary_vals)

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
                node.set('column_invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['column_invisible'] = True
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


class AdvanceBudgetLine(models.Model):
    _name = 'approved.budget.line'
    _description = 'Approved Budget Line'

    approved_budget_id = fields.Many2one(
        'approved.budget',
        string='Advance Budget',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='approved_budget_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='approved_budget_id.currency_id',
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
    advance_amt = fields.Monetary(
        string='Advance Spent',
        currency_field='currency_id',
    )
    approved_amount = fields.Monetary(
        string='Approved Budget',
        currency_field='currency_id',
        store=True,
        readonly=False,
    )

    budget_type = fields.Selection(
        [
            ('revenue', 'Revenue'),
            ('expenditure', 'Expenditure'),
            ('summary', 'Summary'),
        ],
        string='Budget Type',
        required=True,
    )

    budget_percentage = fields.Float(
        string='Budget Percentage',
        required=True,
    )


