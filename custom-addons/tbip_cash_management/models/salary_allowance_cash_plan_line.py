from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
import calendar
from lxml import etree
import json


class SalaryAllowanceCashPlanLine(models.Model):
    _name = 'salary.allowance.cash.plan.line'
    _description = 'Salary & Allowance Cash Plan Line'
    _order = 'sequence, id'

    plan_id = fields.Many2one('salary.allowance.cash.plan', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', related='plan_id.company_id', store=True, readonly=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', related='plan_id.fiscal_year_id', store=True, readonly=True)
    sequence = fields.Integer(default=10)

    account_id = fields.Many2one('account.account', domain="[('company_ids', 'in', [company_id])]")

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

    @api.depends('month_01', 'month_02', 'month_03', 'month_04', 'month_05', 'month_06',
                 'month_07', 'month_08', 'month_09', 'month_10', 'month_11', 'month_12')
    def _compute_total_months(self):
        for rec in self:
            rec.total_months = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))

    @api.depends('approved_budget', 'month_01', 'month_02', 'month_03', 'month_04',
                 'month_05', 'month_06', 'month_07', 'month_08', 'month_09', 'month_10',
                 'month_11', 'month_12')
    def _compute_budget_remaining(self):
        for rec in self:
            total = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))
            rec.budget_remaining = rec.approved_budget - total

    @api.constrains('approved_budget', 'month_01', 'month_02', 'month_03', 'month_04',
                    'month_05', 'month_06', 'month_07', 'month_08', 'month_09', 'month_10',
                    'month_11', 'month_12')
    def _check_no_negative_amount(self):
        """Amounts are positive numbers only."""
        for rec in self:
            currency = rec.currency_id or rec.company_id.currency_id
            negative = [
                fname for fname in ['approved_budget'] + [f'month_{i:02d}' for i in range(1, 13)]
                if float_compare(rec[fname] or 0.0, 0.0, precision_rounding=currency.rounding) < 0
            ]
            if negative:
                fname = negative[0]
                label = (_('Approved Budget') if fname == 'approved_budget'
                         else rec[f'month_label_{fname[-2:]}'] or fname)
                raise ValidationError(_(
                    "Line '%(account)s': %(field)s must be a positive amount."
                ) % {'account': rec.account_id.display_name or _('(no account)'),
                     'field': label})

    @api.constrains('approved_budget', 'month_01', 'month_02', 'month_03', 'month_04',
                     'month_05', 'month_06', 'month_07', 'month_08', 'month_09', 'month_10',
                     'month_11', 'month_12')
    def _check_total_months_vs_budget(self):
        for rec in self:
            if not rec.approved_budget:
                continue
            total = sum(getattr(rec, f'month_{i:02d}') for i in range(1, 13))
            currency = rec.currency_id or rec.company_id.currency_id
            if float_compare(total, rec.approved_budget, precision_rounding=currency.rounding) > 0:
                raise ValidationError(_(
                    "Line '%(account)s': the sum of monthly amounts (%(total)s) "
                    "exceeds the Approved Budget (%(budget)s)."
                ) % {
                    'account': rec.account_id.display_name or _('(no account)'),
                    'total': '%.2f' % total, 'budget': '%.2f' % rec.approved_budget,
                })

    def _default_segment1(self):
        plan_id = self.env.context.get('default_plan_id')
        if plan_id:
            return self.env['salary.allowance.cash.plan'].browse(plan_id).segment1
        return False

    @api.onchange('plan_id')
    def _onchange_plan_id_segment1(self):
        if self.plan_id and self.plan_id.segment1:
            self.segment1 = self.plan_id.segment1
    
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