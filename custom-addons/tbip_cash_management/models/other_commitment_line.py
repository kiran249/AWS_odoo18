from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
import calendar
from lxml import etree
import json


class OtherCommitmentPlanLine(models.Model):
    _name = 'other.commitment.line'
    _description = 'Commitment Lines'
    _order = 'sequence, id'

    plan_id = fields.Many2one('other.commitment', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True, readonly=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', related='plan_id.fiscal_year_id', store=True, readonly=True)
    sequence = fields.Integer(default=10)

    account_id = fields.Many2one('account.account', domain="[('company_ids', 'in', [company_id])]", context={'show_parent_account': True},)
    sub_group_id = fields.Many2one(
        'account.chapter', string='Sub Group',
        compute='_compute_sub_group_id', store=True, readonly=True,
        help="Sub Group of the line's account, as on the Budget Distribution lines.")

    segment1 = fields.Many2one('account.analytic.account', default=lambda s: s._default_segment1(), string='Segment 1')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    commitment_amount = fields.Monetary(
        string='Commitment Amount',
        currency_field='currency_id',
    )

    approved_budget = fields.Monetary()
    month_01 = fields.Monetary(); month_02 = fields.Monetary(); month_03 = fields.Monetary()
    month_04 = fields.Monetary(); month_05 = fields.Monetary(); month_06 = fields.Monetary()
    month_07 = fields.Monetary(); month_08 = fields.Monetary(); month_09 = fields.Monetary()
    month_10 = fields.Monetary(); month_11 = fields.Monetary(); month_12 = fields.Monetary()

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

    total_months = fields.Monetary(compute='_compute_total_months', store=True)
    budget_remaining = fields.Monetary(compute='_compute_budget_remaining', store=True)

    # Quarter totals (fiscal-year quarters: months 1-3, 4-6, 7-9, 10-12),
    # shown after each quarter's months as in the Annual Cash Plan.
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

    @api.depends('plan_id.fiscal_year_id')
    def _compute_month_labels(self):
        for rec in self:
            fy = rec.plan_id.fiscal_year_id
            if fy and fy.date_from:
                start = fy.date_from
                labels = []
                for i in range(12):
                    month_num = ((start.month - 1 + i) % 12) + 1
                    labels.append(calendar.month_abbr[month_num])
            else:
                labels = [f"Month {i + 1}" for i in range(12)]
            for idx, label in enumerate(labels, 1):
                setattr(rec, f'month_label_{idx:02d}', label)

    @api.depends('account_id')
    def _compute_sub_group_id(self):
        for line in self:
            # Lines can carry parent ("view") accounts: read them with the
            # show_parent_account context.
            account = line.account_id.sudo().with_context(show_parent_account=True)
            line.sub_group_id = account.account_chapter_id.id if account else False

    @api.depends('month_01', 'month_02', 'month_03', 'month_04', 'month_05', 'month_06',
                 'month_07', 'month_08', 'month_09', 'month_10', 'month_11', 'month_12')
    def _compute_total_months(self):
        for rec in self:
            rec.total_months = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))

    @api.depends('month_01', 'month_02', 'month_03', 'month_04', 'month_05', 'month_06',
                 'month_07', 'month_08', 'month_09', 'month_10', 'month_11', 'month_12')
    def _compute_quarter_totals(self):
        for rec in self:
            for q in range(1, 5):
                rec[f'quarter_{q}_total'] = sum(
                    rec[f'month_{i:02d}'] for i in range(q * 3 - 2, q * 3 + 1))

    @api.depends('approved_budget', 'month_01', 'month_02', 'month_03', 'month_04',
                 'month_05', 'month_06', 'month_07', 'month_08', 'month_09', 'month_10',
                 'month_11', 'month_12', 'commitment_amount', 'plan_id.commitment_creation_method')
    def _compute_budget_remaining(self):
        for rec in self:
            total = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))
            if rec.plan_id.commitment_creation_method == 'manual_entry':
                rec.budget_remaining = rec.commitment_amount - total
            else:
                rec.budget_remaining = rec.approved_budget - total

    @api.constrains('commitment_amount', 'month_01', 'month_02', 'month_03', 'month_04',
                    'month_05', 'month_06', 'month_07', 'month_08', 'month_09', 'month_10',
                    'month_11', 'month_12')
    def _check_no_negative_amount(self):
        """Commitment amounts are never negative (T04 FIN.P04.05)."""
        for rec in self:
            currency = rec.currency_id or rec.company_id.currency_id
            negative = [
                fname for fname in ['commitment_amount'] + [f'month_{i:02d}' for i in range(1, 13)]
                if float_compare(rec[fname], 0.0, precision_rounding=currency.rounding) < 0
            ]
            if negative:
                label = (_('Commitment Amount') if negative[0] == 'commitment_amount'
                         else rec[f'month_label_{negative[0][-2:]}'] or negative[0])
                raise ValidationError(_(
                    "Line '%(account)s': %(field)s cannot be negative."
                ) % {'account': rec.account_id.display_name or _('(no account)'),
                     'field': label})

    @api.constrains('approved_budget', 'month_01', 'month_02', 'month_03', 'month_04',
                     'month_05', 'month_06', 'month_07', 'month_08', 'month_09', 'month_10',
                     'month_11', 'month_12', 'commitment_amount')
    def _check_total_months_vs_budget(self):
        # A Budget Distribution revision keeps the closed months as they were:
        # they can exceed a lowered budget (see _apply_distribution_revision).
        if self.env.context.get('salary_revision_update'):
            return
        for rec in self:
            is_manual = rec.plan_id.commitment_creation_method == 'manual_entry'
            if not is_manual and not rec.approved_budget:
                continue
            if is_manual and not rec.commitment_amount:
                continue
            
            total = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))
            limit_amount = rec.commitment_amount if is_manual else rec.approved_budget
                
            currency = rec.currency_id or rec.company_id.currency_id
            if float_compare(total, limit_amount, precision_rounding=currency.rounding) > 0:
                limit_label = _("Commitment Amount") if is_manual else _("Approved Budget")
                raise ValidationError(_(
                    "Line '%(account)s': the sum of monthly amounts (%(total)s) "
                    "exceeds the %(limit_label)s (%(budget)s)."
                ) % {
                    'account': rec.account_id.display_name or _('(no account)'),
                    'total': '%.2f' % total, 
                    'limit_label': limit_label,
                    'budget': '%.2f' % limit_amount,
                })

    def _default_segment1(self):
        plan_id = self.env.context.get('default_plan_id')
        if plan_id:
            return self.env['other.commitment'].browse(plan_id).segment1
        return False

    @api.onchange('plan_id')
    def _onchange_plan_id_segment1(self):
        if self.plan_id and self.plan_id.segment1:
            self.segment1 = self.plan_id.segment1

    def write(self, vals):
        # Lines carry parent ("view") accounts; see OtherCommitmentPlan.write.
        return super(OtherCommitmentPlanLine, self.with_context(show_parent_account=True)).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        # Prevent manual UI creation if the plan is set to 'Pull from Distribution'
        if not self.env.context.get('from_fetch_budget'):
            for vals in vals_list:
                plan_id = vals.get('plan_id')
                if plan_id:
                    plan = self.env['other.commitment'].browse(plan_id)
                    if plan.commitment_type == 'other' and plan.commitment_creation_method == 'pull_from_distribution':
                        raise ValidationError(_(
                            "You cannot manually add lines when the Creation Method is 'Pull from Approved Distribution'. "
                            "Please use the 'Fetch from Budget' button instead."
                        ))
        # Lines can carry parent ("view") accounts.
        return super(OtherCommitmentPlanLine, self.with_context(show_parent_account=True)).create(vals_list)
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