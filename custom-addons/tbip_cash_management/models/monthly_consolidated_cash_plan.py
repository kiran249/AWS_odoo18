import json
import calendar
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from lxml import etree


class MonthlyConsolidatedCashPlan(models.Model):
    _name = 'monthly.consolidated.cash.plan'
    _description = 'Monthly Consolidated Cash Plan'
    _inherit = ['mail.thread', 'auth.document.mixin']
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
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)

    plan_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Plan Type', required=True, tracking=True)

    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', default='tier1', tracking=True)

    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1',
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )

    is_national = fields.Boolean(
        string='National Consolidation',
        default=False,
    )

    month_selection = fields.Selection(
        selection='_get_month_selection',
        string='Month',
        required=True,
        tracking=True,
    )
    month_display = fields.Char(
        string='Month/Year',
        compute='_compute_month_display',
        store=True,
        help='Displays the calendar month and year derived from the selected Fiscal Year and Month.'
    )
    month_index = fields.Integer(
        string='Month Index (FY Position)',
        compute='_compute_month_index',
        store=True,
        help='Indicates the position of the selected calendar month within the Fiscal Year, from 1 to 12.'
    )

    line_ids = fields.One2many(
        'monthly.consolidated.cash.plan.line',
        'consolidated_plan_id',
        string='Lines',
    )

    # ── Selections ──
    @api.model
    def _get_month_selection(self):
        return [(str(i), calendar.month_name[i]) for i in range(1, 13)]

    # ── Computes ──
    @api.depends('tier')
    def _compute_segment1_domain(self):
        for rec in self:
            domain = [
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
            ]
            if rec.tier == 'tier2':
                domain.append(('tier_type_id.tier', '=', '2'))
            else:
                domain.append(('tier_type_id.tier', '=', '1'))
            rec.segment1_domain = json.dumps(domain)

    @api.depends('fiscal_year_id', 'month_selection')
    def _compute_month_index(self):
        for rec in self:
            if rec.fiscal_year_id and rec.fiscal_year_id.date_from and rec.month_selection:
                fy_start = rec.fiscal_year_id.date_from.month
                rec.month_index = ((int(rec.month_selection) - fy_start) % 12) + 1
            else:
                rec.month_index = 0

    @api.depends('fiscal_year_id', 'month_selection')
    def _compute_month_display(self):
        for rec in self:
            fy = rec.fiscal_year_id
            if fy and fy.date_from and rec.month_selection:
                cal_month = int(rec.month_selection)
                fy_start_month = fy.date_from.month
                cal_year = (
                    fy.date_from.year
                    if cal_month >= fy_start_month
                    else fy.date_from.year + 1
                )
                rec.month_display = f"{calendar.month_name[cal_month]} {cal_year}"
            else:
                rec.month_display = ''

    @api.constrains(
        'company_id', 'fiscal_year_id', 'plan_type',
        'segment1', 'tier', 'month_selection', 'is_national',
    )
    def _check_unique_monthly_consolidated(self):
        for rec in self:
            domain = [
                ('id',              '!=', rec.id),
                ('company_id',      '=',  rec.company_id.id),
                ('fiscal_year_id',  '=',  rec.fiscal_year_id.id),
                ('plan_type',       '=',  rec.plan_type),
                ('tier',            '=',  rec.tier),
                ('month_selection', '=',  rec.month_selection),
                ('is_national',     '=',  rec.is_national),
            ]
            if rec.is_national:
                domain.append(('segment1', '=', False))
            else:
                domain.append(('segment1', '=', rec.segment1.id))

            if self.search_count(domain):
                raise ValidationError(_(
                    "A Monthly Consolidated Cash Plan for this Fiscal Year, "
                    "Plan Type, Tier, Month and %s already exists."
                ) % (_("organisation") if not rec.is_national else _("national level")))
    
    def _get_expected_t2_segments(self):
        """
        T2 organisations expected to have an approved Monthly Cash Plan for
        this Fiscal Year / Ministry / Plan Type — defined by which T2 orgs
        actually received a line-item share in the Tier I Budget Distribution
        (same source of truth used for Annual Cash Plan consolidation).
        Independent of month_selection since the underlying budget allocation
        doesn't change month to month.
        """
        self.ensure_one()

        distributions_t1 = self.env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id',     '=', self.company_id.id),
            ('state',          '=', 'approved'),
            ('x_active',       '=', True),
            ('segment1',       '=', self.segment1.id),
        ])

        if not distributions_t1:
            raise ValidationError(_(
                "No approved Budget Distribution (T1) found for Fiscal Year "
                "'%(fy)s' and Organisation '%(org)s'.\n\n"
                "Cannot determine which Tier II entities are expected to "
                "submit a Monthly Cash Plan without it."
            ) % {
                'fy':  self.fiscal_year_id.name,
                'org': self.segment1.name,
            })

        # Debt organisations submit Public Debt plans, which this consolidation
        # does not read (see base_domain in consolidate_monthly_data), so they
        # are not expected here, the same as the Annual consolidation.
        return self.env['consolidated.cash.plan']._expected_t2_segments_from(
            distributions_t1, self.segment1, self.plan_type)
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                is_national = vals.get('is_national', False)
                plan_type = vals.get('plan_type', 'expenditure')
                prefix = 'national.monthly.consolidated' if is_national else 'monthly.consolidated'
                seq_code = f'{prefix}.cash.plan.{plan_type}'
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(seq_code) or 'New'
                )
        return super().create(vals_list)

    def unlink(self):
        if any(rec.state == 'confirmed' for rec in self):
            raise ValidationError(_(
                "Confirmed Monthly Consolidated Cash Plans cannot be deleted."
            ))
        return super().unlink()


    def consolidate_monthly_data(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before consolidating."))
        if not self.segment1:
            raise ValidationError(_("Please set a Ministry (Segment 1) before consolidating."))
        if not self.month_selection:
            raise ValidationError(_("Please select a Month before consolidating."))

        base_domain = [
            ('company_id',      '=', self.company_id.id),
            ('fiscal_year_id',  '=', self.fiscal_year_id.id),
            ('plan_type',       '=', self.plan_type),
            ('month_selection', '=', self.month_selection),
            ('is_debt_plan',    '=', False),
            ('segment1.is_debt', '=', False),
        ]

        t1_plans = self.env['monthly.cash.plan'].search(base_domain + [
            ('tier', '=', 'tier1'),
            ('segment1', '=', self.segment1.id),
            ('state', '=', 'approved'),
        ])

        t2_plans_all = self.env['monthly.cash.plan'].search(base_domain + [
            ('tier', '=', 'tier2'),
            ('segment1', 'child_of', self.segment1.id),
            ('segment1', '!=', self.segment1.id),
            ('state', '!=', 'cancelled'),
        ])

        # ── Hard stop: any T2 Monthly Cash Plan still Draft / Pending Approval ──
        blocking = t2_plans_all.filtered(lambda p: p.state in ('draft', 'pending_approval'))
        if blocking:
            details = '\n'.join(
                "%s — %s (%s)" % (
                    p.segment1.name, p.name,
                    dict(p._fields['state'].selection).get(p.state, p.state)
                )
                for p in blocking
            )
            raise ValidationError(_(
                "The following Tier II Monthly Cash Plans must be approved (or "
                "cancelled) before this Consolidation can proceed:\n\n"
                "%(details)s"
            ) % {'details': details})

        approved_t2_plans = t2_plans_all.filtered(lambda p: p.state == 'approved')

        # ── Soft warning: expected T2 orgs with no approved plan this month ────
        expected_t2_segments = self._get_expected_t2_segments()
        approved_t2_segments = approved_t2_plans.mapped('segment1')
        missing_segments = expected_t2_segments - approved_t2_segments

        if missing_segments and not self.env.context.get('force_consolidate'):
            wizard = self.env['monthly.consolidated.cash.plan.missing.t2.wizard'].create({
                'consolidated_plan_id': self.id,
                'missing_segment_ids': [(6, 0, missing_segments.ids)],
            })
            return {
                'type': 'ir.actions.act_window',
                'name': _('Missing Tier II Monthly Cash Plans'),
                'res_model': 'monthly.consolidated.cash.plan.missing.t2.wizard',
                'view_mode': 'form',
                'res_id': wizard.id,
                'target': 'new',
            }

        source_plans = t1_plans | approved_t2_plans

        if not source_plans:
            raise ValidationError(_(
                "No approved Monthly Cash Plans found for:\n"
                "  Fiscal Year : %s\n"
                "  Month       : %s\n"
                "  Plan Type   : %s\n"
                "  Ministry    : %s\n\n"
                "Make sure the relevant Monthly Cash Plans are in 'Approved' state."
            ) % (
                self.fiscal_year_id.name,
                self.month_display,
                dict(self._fields['plan_type'].selection).get(
                    self.plan_type, self.plan_type),
                self.segment1.name,
            ))

        # ── Wipe and rebuild lines (unchanged from existing implementation) ────
        self.line_ids.unlink()

        lines_to_create = []
        for line in source_plans.mapped('line_ids'):
            vals = {
                'consolidated_plan_id': self.id,
                'account_id':           line.account_id.id,
                'segment1':             line.segment1.id if line.segment1 else False,
                'segment2':             line.segment2.id if line.segment2 else False,
                'segment3':             line.segment3.id if line.segment3 else False,
                'segment4':             line.segment4.id if line.segment4 else False,
                'segment5':             line.segment5.id if line.segment5 else False,
                'segment6':             line.segment6.id if line.segment6 else False,
                'segment7':             line.segment7.id if line.segment7 else False,
                'segment8':             line.segment8.id if line.segment8 else False,
                'segment9':             line.segment9.id if line.segment9 else False,
                'segment10':            line.segment10.id if line.segment10 else False,
                'approved_budget':      line.approved_budget,
                'planned_amount':       line.planned_amount,
                'quarter_cash_plan_balance': line.quarter_cash_plan_balance,
                'source_segment1_ids':  [(6, 0, [line.segment1.id])] if line.segment1 else [],
            }
            lines_to_create.append(vals)

        if lines_to_create:
            self.env['monthly.consolidated.cash.plan.line'].create(lines_to_create)

        return len(lines_to_create)

    def consolidate_all_monthly_data(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before consolidating."))
        if not self.month_selection:
            raise ValidationError(_("Please select a Month before consolidating."))

        source_plans = self.env['monthly.cash.plan'].search([
            ('company_id',      '=', self.company_id.id),
            ('fiscal_year_id',  '=', self.fiscal_year_id.id),
            ('plan_type',       '=', self.plan_type),
            ('month_selection', '=', self.month_selection),
            ('state',           '=', 'approved'),
            # Revenue and expenditure alike: Tier 1 plans carry the
            # organisation's own lines and Tier 2 plans those of the
            # organisations under it, so both are read without overlap.
            # Public Debt plans have no tier and are added on their own.
            '|', ('tier', 'in', ('tier1', 'tier2')), ('is_debt_plan', '=', True),
        ])

        if not source_plans:
            raise ValidationError(_(
                "No approved Monthly Cash Plans found for:\n"
                "  Fiscal Year : %s\n"
                "  Month       : %s\n"
                "  Plan Type   : %s\n\n"
                "Make sure the Monthly Cash Plans are in 'Approved' state."
            ) % (
                self.fiscal_year_id.name,
                self.month_display,
                dict(self._fields['plan_type'].selection).get(
                    self.plan_type, self.plan_type),
            ))

        self.line_ids.unlink()

        lines_to_create = []
        for line in source_plans.mapped('line_ids'):
            lines_to_create.append({
                'consolidated_plan_id': self.id,
                'account_id':           line.account_id.id,
                'segment1':             line.segment1.id if line.segment1 else False,
                'segment2':             line.segment2.id if line.segment2 else False,
                'segment3':             line.segment3.id if line.segment3 else False,
                'segment4':             line.segment4.id if line.segment4 else False,
                'segment5':             line.segment5.id if line.segment5 else False,
                'segment6':             line.segment6.id if line.segment6 else False,
                'segment7':             line.segment7.id if line.segment7 else False,
                'segment8':             line.segment8.id if line.segment8 else False,
                'segment9':             line.segment9.id if line.segment9 else False,
                'segment10':            line.segment10.id if line.segment10 else False,
                'approved_budget':      line.approved_budget,
                'planned_amount':       line.planned_amount,
                'quarter_cash_plan_balance': line.quarter_cash_plan_balance,
                'source_segment1_ids':  [(6, 0, [line.segment1.id])] if line.segment1 else [],
            })

        if lines_to_create:
            self.env['monthly.consolidated.cash.plan.line'].create(lines_to_create)

        return len(lines_to_create)
    
    # ── get_views: segment visibility only ──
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
                if not field_name:
                    continue
                if not field_name.startswith('segment'):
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
        


class MonthlyConsolidatedCashPlanLine(models.Model):
    _name = 'monthly.consolidated.cash.plan.line'
    _description = 'Monthly Consolidated Cash Plan Line'
    _order = 'sequence, id'

    consolidated_plan_id = fields.Many2one(
        'monthly.consolidated.cash.plan',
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
        'monthly_consolidated_line_source_seg1_rel',
        'line_id',
        'segment1_id',
        string='Source Organisations',
        readonly=True,
    )
    source_count = fields.Integer(
        string='# Orgs',
        compute='_compute_source_count',
        store=True,
        help='Number of source organisations whose monthly cash plan data '
         'was consolidated into this line.'
    )

    account_id = fields.Many2one(
        'account.account',
        string='Account',
        domain="[('company_ids', 'in', [company_id])]",
        context={'show_parent_account': True},
    )

    account_chapter_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_account_chapter_id',
        store=True,
        readonly=True,
        help='Sub Group of the account, read under sudo so parent/restricted '
             'accounts fetched from the budget do not raise an access error.',
    )

    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_account_chapter_id(self):
        # Read under sudo with show_parent_account, as annual.cash.plan.line
        # does: plan accounts may be parent / restricted ones.
        for line in self:
            line.account_chapter_id = line.account_id.sudo().with_context(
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

    approved_budget = fields.Monetary(string='Approved Budget', readonly=True,help='Approved annual budget amount carried forward from the source '
         'Monthly Cash Plan line during consolidation.')
    planned_amount  = fields.Monetary(string='Planned Amount',  readonly=True,help='Monthly cash amount planned by the source Monthly Cash Plan lines '
         'and included in this consolidated plan.')
    quarter_cash_plan_balance = fields.Monetary(
        string='Quarter Cash Plan Balance', readonly=True,
        help='Quarter Cash Plan Balance of the source Monthly Cash Plan line, '
             'carried forward during consolidation: the quarter\'s Annual Cash '
             'Plan amount less what the other Monthly Cash Plans of the quarter '
             'have planned, as it stood when that plan was approved.')
    month_display = fields.Char(
        related='consolidated_plan_id.month_display',
        string='Month',
        store=False,
        readonly=True,
    )    

    # ── Computes ──
    @api.depends('source_segment1_ids')
    def _compute_source_count(self):
        for rec in self:
            rec.source_count = len(rec.source_segment1_ids)

    # ── get_views: segment visibility only ──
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