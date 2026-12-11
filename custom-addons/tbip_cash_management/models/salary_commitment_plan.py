from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
import json
from collections import defaultdict
from datetime import date


class SalaryAllowanceCommitmentPlan(models.Model):
    _name = 'salary.commitment.plan'
    _description = 'Salary & Allowance Commitment Plan'
    _inherit = ['mail.thread']
    _order = 'name desc'

    name = fields.Char(string='Reference', readonly=True, copy=False, tracking=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', required=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, store=True, readonly=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', store=True, readonly=True)
    active = fields.Boolean(default=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled'),
    ], default='draft', tracking=True)

    tier = fields.Selection([('tier1', 'Tier 1'), ('tier2', 'Tier 2')], required=True, tracking=True)

    segment1 = fields.Many2one('account.analytic.account', string='Segment 1', required=True)
    segment1_domain = fields.Char(compute='_compute_segment1_domain', store=False)

    line_ids = fields.One2many('salary.commitment.plan.line', 'plan_id')

    source_distribution_id = fields.Many2one(
        'budget.distribution.t1', readonly=True, copy=False, tracking=True,
        help="The Budget Distribution (T1) this plan's lines were fetched from.",
    )

    quarter_groups_json = fields.Char(compute='_compute_quarter_groups_json', store=False)
    left_col_count = fields.Integer(compute='_compute_left_col_count', store=False)

    planning_method = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
    ], string='Planning Method',
       compute='_compute_planning_method',
       store=False)

    @api.depends()
    def _compute_planning_method(self):
        method = self.env['ir.config_parameter'].sudo().get_param(
            'salary_allowance.planning_method_encumbrance', 'manual'
        )
        for rec in self:
            rec.planning_method = method

    # ── same quarter-header / column-count computes as annual.cash.plan ──
    @api.depends('fiscal_year_id')
    def _compute_quarter_groups_json(self):
        import json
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
                year_offset = (start.month - 1 + m_start - 1) // 12
                yr = start.year + year_offset
                end_year_offset = (start.month - 1 + m_end - 1) // 12
                end_yr = start.year + end_year_offset
                label = f"Q{q} {yr}" if yr == end_yr else f"Q{q} {yr}-{end_yr}"
                groups.append({
                    "label": label,
                    "columns": [f"month_{i:02d}" for i in range(m_start, m_end + 1)],
                })
            rec.quarter_groups_json = json.dumps(groups)

    @api.depends('company_id')
    def _compute_left_col_count(self):
        for rec in self:
            company_plans = rec.company_id.allowed_analytic_plan_ids
            mapped_plans = self.env['account.analytic.plan'].search([
                ('segments', 'in', [f'segment{i}' for i in range(1, 11)])
            ])
            visible_segments = len(company_plans & mapped_plans)
            rec.left_col_count = 3 + visible_segments  # sequence + account + approved_budget

    @api.depends('tier')
    def _compute_segment1_domain(self):
        import json
        for rec in self:
            domain = [
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
            ]
            if rec.tier == 'tier1':
                domain.append(('tier_type_id.tier', '=', '1'))
            elif rec.tier == 'tier2':
                domain.append(('tier_type_id.tier', '=', '2'))
            rec.segment1_domain = json.dumps(domain)

    def _get_sequence_code(self):
        return f'salary.salary.commitment.plan.{self.tier}'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                # tier not known until vals has it; default sequence per tier
                tier = vals.get('tier', 'tier1')
                seq_code = f'salary.commitment.plan.{tier}'
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or 'New'
        return super().create(vals_list)

    def unlink(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only plans in Draft status can be deleted."))
        return super().unlink()

    # ─────────────────────────────────────────────
    # Fetch from Budget — expenditure lines, salary/allowance accounts only
    # ─────────────────────────────────────────────
    def fetch_from_budget(self):
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before fetching budget data."))
        if not self.segment1:
            raise ValidationError(_("Please set a Segment 1 (Organization) before fetching budget data."))

        distributions_t1 = self.env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'approved'),
            ('x_active', '=', True),
        ])
        if not distributions_t1:
            raise ValidationError(_(
                "No approved Budget Distribution (T1) found for Fiscal Year '%(fy)s'."
            ) % {'fy': self.fiscal_year_id.name})

        if self.tier == 'tier1':
            distributions_t1 = distributions_t1.filtered(
                lambda d: d.segment1 and d.segment1.id == self.segment1.id
            )
        else:  # tier2
            ancestor_segments = self.env['account.analytic.account'].search([
                ('id', 'parent_of', self.segment1.id),
            ])
            distributions_t1 = distributions_t1.filtered(
                lambda d: d.segment1 and d.segment1 in ancestor_segments
                          and d.segment1.id != self.segment1.id
            )

        if not distributions_t1:
            raise ValidationError(_(
                "No approved Budget Distribution (T1) found for Fiscal Year '%(fy)s' "
                "and Organisation '%(org)s'."
            ) % {'fy': self.fiscal_year_id.name, 'org': self.segment1.name})

        source_lines = distributions_t1.mapped('expenditure_line_ids')

        if self.tier == 'tier1':
            source_lines = source_lines.filtered(
                lambda l: l.segment1 and l.segment1.id == self.segment1.id
            )
        else:
            allowed_segments = self.env['account.analytic.account'].search([
                ('id', 'child_of', self.segment1.id),
            ])
            source_lines = source_lines.filtered(
                lambda l: l.segment1 and l.segment1 in allowed_segments
            )

        # ── Salary & Allowance filter — the whole point of this model ──
        source_lines = source_lines.filtered(
            lambda l: l.account_id and l.account_id._is_salary_allowance_account()
        )

        if not source_lines:
            raise ValidationError(_(
                "No Salary & Allowance expenditure lines found for Fiscal Year "
                "'%(fy)s' and Organisation '%(org)s'."
            ) % {'fy': self.fiscal_year_id.name, 'org': self.segment1.name})

        distributions_t1.ensure_one()
        self.source_distribution_id = distributions_t1.id

        def _line_key(rec):
            return (
                rec.account_id.id, rec.segment1.id, rec.segment2.id, rec.segment3.id,
                rec.segment4.id, rec.segment5.id, rec.segment6.id, rec.segment7.id,
                rec.segment8.id, rec.segment9.id, rec.segment10.id,
            )

        existing_map = {_line_key(l): l for l in self.line_ids}
        agg = defaultdict(float)
        meta = {}
        for dist_line in source_lines:
            key = _line_key(dist_line)
            agg[key] += dist_line.revised_distribution
            meta[key] = dist_line

        lines_to_create = []
        for key, total_approved in agg.items():
            dist_line = meta[key]
            existing_line = existing_map.get(key)
            if existing_line:
                existing_line.approved_budget = total_approved
            else:
                lines_to_create.append({
                    'plan_id': self.id,
                    'account_id': dist_line.account_id.id,
                    'segment1': dist_line.segment1.id,
                    'segment2': dist_line.segment2.id,
                    'segment3': dist_line.segment3.id,
                    'segment4': dist_line.segment4.id,
                    'segment5': dist_line.segment5.id,
                    'segment6': dist_line.segment6.id,
                    'segment7': dist_line.segment7.id,
                    'segment8': dist_line.segment8.id,
                    'segment9': dist_line.segment9.id,
                    'segment10': dist_line.segment10.id,
                    'approved_budget': total_approved,
                })
        if lines_to_create:
            self.env['salary.commitment.plan.line'].create(lines_to_create)

    # ─────────────────────────────────────────────
    # Distribution — manual / equal only, no locked-month concept here
    # ─────────────────────────────────────────────
    def distribute_data(self):
        self.ensure_one()
        if self.planning_method == 'manual':
            raise UserError(_("Distribution is not applicable for Manual planning method."))
        if not self.line_ids:
            raise UserError(_("No lines found. Please fetch budget data first."))

        currency = self.currency_id or self.company_id.currency_id
        precision = currency.decimal_places
        for line in self.line_ids:
            if not line.approved_budget:
                continue
            base_amount = round(line.approved_budget / 12, precision)
            vals = {f'month_{i:02d}': base_amount for i in range(1, 13)}
            distributed_total = base_amount * 12
            rounding_diff = round(line.approved_budget - distributed_total, precision)
            if rounding_diff:
                vals['month_12'] = round(vals['month_12'] + rounding_diff, precision)
            line.write(vals)

    # ─────────────────────────────────────────────
    # Encumbrance creation on approval
    # ─────────────────────────────────────────────
    def _fy_index_to_date(self, fy_idx):
        self.ensure_one()
        fy = self.fiscal_year_id
        cal_month = ((fy.date_from.month - 1 + fy_idx - 1) % 12) + 1
        year_offset = (fy.date_from.month - 1 + fy_idx - 1) // 12
        return date(fy.date_from.year + year_offset, cal_month, 1)

    def _get_segment_field_map(self):
        AnalyticPlan = self.env['account.analytic.plan']
        AnalyticLine = self.env['account.analytic.line']
        field_map = {}
        for i in range(1, 11):
            plan = AnalyticPlan.search([('segments', '=', f'segment{i}')], limit=1)
            if not plan:
                continue
            al_field = plan._column_name() if hasattr(plan, '_column_name') else None
            if al_field and al_field in AnalyticLine._fields:
                field_map[f'segment{i}'] = al_field
        return field_map

    def _create_salary_encumbrances(self):
        """Called on approval. One encumbrance analytic line per non-zero
        month, positive amount, dated the 1st of that calendar month."""
        self.ensure_one()
        segment_field_map = self._get_segment_field_map()
        AnalyticLine = self.env['account.analytic.line']

        lines_to_create = []
        for plan_line in self.line_ids:
            for fy_idx in range(1, 13):
                amount = getattr(plan_line, f'month_{fy_idx:02d}')
                if not amount:
                    continue
                existing = AnalyticLine.search([
                    ('salary_encumbrance_source_line_id', '=', plan_line.id),
                    ('salary_encumbrance_fy_index', '=', fy_idx),
                ], limit=1)
                if existing:
                    continue
                vals = {
                    'name': _('[%(plan)s] Salary/Allowance Commitment - %(month)s') % {
                        'plan': self.name,
                        'month': self._fy_index_to_date(fy_idx).strftime('%B %Y'),
                    },
                    'date': self._fy_index_to_date(fy_idx),
                    'company_id': self.company_id.id,
                    'general_account_id': plan_line.account_id.id,
                    'amount': amount,
                    'is_encumbrance': True,
                    'salary_encumbrance_source_line_id': plan_line.id,
                    'salary_encumbrance_fy_index': fy_idx,
                }
                for i in range(1, 11):
                    al_field = segment_field_map.get(f'segment{i}')
                    seg_value = getattr(plan_line, f'segment{i}')
                    if al_field and seg_value:
                        vals[al_field] = seg_value.id
                lines_to_create.append(vals)

        if lines_to_create:
            AnalyticLine.create(lines_to_create)

    def _delete_salary_encumbrances(self):
        AnalyticLine = self.env['account.analytic.line']
        for rec in self:
            AnalyticLine.search([
                ('salary_encumbrance_source_line_id', 'in', rec.line_ids.ids),
            ]).unlink()

    def write(self, vals):
        res = super().write(vals)
        if vals.get('active') is False or vals.get('state') in ('cancelled', 'draft'):
            self._delete_salary_encumbrances()
        return res
    
    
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

                if field_name == 'segment1_domain':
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
                    pass

                else:
                    allowed_field  = f'allowed_{field_name}_ids'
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

        list_meta = res['views'].get('list')
        if list_meta and list_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(list_meta['arch'].encode('utf-8'))
                company = self.env.company
                for btn in tree_arch.xpath('//header/button'):
                    btn_name = btn.get('name')
                    if btn_name == 'action_payment_validate_tier' and company.mass_validate_label:
                        btn.set('string', company.mass_validate_label)
                    elif btn_name == 'action_payment_reject_tier' and company.mass_reject_label:
                        btn.set('string', company.mass_reject_label)
                list_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')
            except Exception:
                pass

        return res



