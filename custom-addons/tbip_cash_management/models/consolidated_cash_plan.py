import json
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from lxml import etree
from collections import defaultdict


class ConsolidatedCashPlan(models.Model):
    _name = 'consolidated.cash.plan'
    _description = 'Consolidated Cash Plan'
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
    ], string='Status', default='draft', tracking=True)
    
    plan_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Plan Type', required=True, tracking=True)

    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', default="tier1", tracking=True)

    
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1',
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )


    line_ids = fields.One2many(
        'consolidated.cash.plan.line',
        'consolidated_plan_id',
        string='Consolidated Lines',
    )

    quarter_groups_json = fields.Char(
        compute='_compute_quarter_groups_json',
        store=False,
    )

    source_plan_ids = fields.Many2many(
        'annual.cash.plan',
        'consolidated_plan_source_acp_rel',
        'consolidated_plan_id',
        'annual_plan_id',
        string='Source Annual Cash Plans',
        readonly=True,
        copy=False,
        help='The T1/T2 Annual Cash Plans consolidated into this record. '
            'Used to generate Monthly Cash Plans once this Consolidated '
            'Plan is approved by the National Treasury.',
    )

    # Tier II organisations of the Budget Distribution (T1) that have no
    # approved Annual Cash Plan yet - shown on the form. Live (not stored):
    # Consolidate raises on Draft/Pending plans, which would roll back a write.
    not_submitted_segment_ids = fields.Many2many(
        'account.analytic.account',
        string='Not Submitted Yet',
        compute='_compute_not_submitted',
    )
    not_submitted_summary = fields.Text(
        string='Not Submitted Details',
        compute='_compute_not_submitted',
    )

    @api.depends('fiscal_year_id', 'segment1', 'plan_type', 'company_id', 'state')
    def _compute_not_submitted(self):
        Segment = self.env['account.analytic.account']
        for rec in self:
            status = rec._t2_submission_status() if rec.id else {}
            segments = Segment.browse([s.id for s in status])
            rec.not_submitted_segment_ids = [(6, 0, segments.ids)]
            rec.not_submitted_summary = '\n'.join(
                '%s — %s' % (seg.display_name, status[seg])
                for seg in segments.sorted('display_name')
            )

    def _t2_submission_status(self):
        """{T2 segment: status label} for the Tier II organisations that
        hold up consolidation: plans still in Draft / Pending Approval, and
        organisations of the approved Budget Distribution (T1) without an
        approved Annual Cash Plan. Same rules as consolidate_data()."""
        self.ensure_one()
        if not (self.fiscal_year_id and self.segment1 and self.plan_type):
            return {}
        env = self.env(su=True)
        env = env(context=dict(env.context, show_parent_account=True))
        company = self.company_id or self.env.company

        distributions = env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id',     '=', company.id),
            ('state',          '=', 'approved'),
            ('x_active',       '=', True),
            ('segment1',       '=', self.segment1.id),
        ])
        expected = (self._expected_t2_segments_from(
            distributions, self.segment1, self.plan_type)
            if distributions else env['account.analytic.account'])

        t2_plans = env['annual.cash.plan'].search([
            ('company_id',       '=', company.id),
            ('fiscal_year_id',   '=', self.fiscal_year_id.id),
            ('plan_type',        '=', self.plan_type),
            ('is_debt_plan',     '=', False),
            ('segment1.is_debt', '=', False),
            ('tier',             '=', 'tier2'),
            ('segment1',         'child_of', self.segment1.id),
            ('segment1',         '!=', self.segment1.id),
            ('state',            '!=', 'cancelled'),
        ])
        state_labels = dict(t2_plans._fields['state']._description_selection(env))

        status = {}
        # Pending Approval: these block consolidation.
        for plan in t2_plans.filtered(lambda p: p.state == 'pending_approval'):
            label = '%s (%s)' % (state_labels.get(plan.state, plan.state), plan.name)
            seg = plan.segment1
            status[seg] = '%s, %s' % (status[seg], label) if seg in status else label
        # In the distribution, but no approved plan yet.
        approved = t2_plans.filtered(lambda p: p.state == 'approved').mapped('segment1')
        for seg in expected - approved:
            draft_plans = t2_plans.filtered(lambda p: p.segment1 == seg and p.state == 'draft')
            if draft_plans:
                labels = ['%s (%s)' % (state_labels.get(p.state, p.state), p.name) for p in draft_plans]
                status.setdefault(seg, ', '.join(labels))
            else:
                status.setdefault(seg, _('Not Created'))
        return status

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


    # One active plan per Fiscal Year, Plan Type, Ministry and Tier. Archived
    # plans (old revisions) are not counted, so a revision can be created:
    # the revision engine archives the source plan, then copies it.
    @api.constrains('company_id', 'fiscal_year_id', 'plan_type', 'segment1', 'tier', 'active')
    def _check_unique_consolidated_plan(self):
        for rec in self.filtered('active'):
            if self.search_count([
                ('id', '!=', rec.id),
                ('company_id', '=', rec.company_id.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('plan_type', '=', rec.plan_type),
                ('segment1', '=', rec.segment1.id),
                ('tier', '=', rec.tier),
            ], limit=1):
                raise ValidationError(_(
                    'A Consolidated Cash Plan for this Fiscal Year, Plan Type, '
                    'Ministry already exists.'
                ))
    
    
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
                # Default to tier1 when tier is unset or explicitly 'tier1'
                domain.append(('tier_type_id.tier', '=', '1'))
            rec.segment1_domain = json.dumps(domain)



    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                plan_type = vals.get('plan_type', 'expenditure')
                seq_code = f'consolidated.cash.plan.{plan_type}'
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(seq_code) or 'New'
                )
        return super().create(vals_list)


    def unlink(self):
        if any(rec.state == 'approved' for rec in self):
            raise ValidationError(_(
                "Approved Consolidated Cash Plans cannot be deleted. "
            ))
        return super().unlink()
    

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
        for line in source_plans.mapped('line_ids').filtered(lambda l: not l.segment1.is_debt):
            vals = {
                'consolidated_plan_id': self.id,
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
            self.env['consolidated.cash.plan.line'].create(lines_to_create)
 
        return len(lines_to_create)
 
 
    def _get_expected_t2_segments(self):
        """
        T2 organisations expected to have their own approved Annual Cash Plan
        before Tier I consolidation — defined as any T2 org that actually
        received a line-item share in the Tier I ministry's approved Budget
        Distribution (revenue_line_ids for revenue plans, expenditure_line_ids
        for expenditure plans). Orgs with no allocation in the distribution
        are not expected to submit anything, so they're correctly excluded.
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
                "submit an Annual Cash Plan without it."
            ) % {
                'fy':  self.fiscal_year_id.name,
                'org': self.segment1.name,
            })

        return self._expected_t2_segments_from(
            distributions_t1, self.segment1, self.plan_type)

    @api.model
    def _expected_t2_segments_from(self, distributions_t1, t1_segment, plan_type,
                                   exclude_debt=True):
        """T2 organisations with a line in the given distributions."""
        if plan_type == 'revenue':
            source_lines = distributions_t1.mapped('revenue_line_ids')
        else:
            source_lines = distributions_t1.mapped('expenditure_line_ids')

        line_segments = source_lines.mapped('segment1')

        # Exclude the T1 org itself — its own direct allocation is covered by
        # the t1_plans check in consolidate_data(), not the T2 completeness check.
        # Debt organisations submit Public Debt plans, not Annual Cash Plans.
        return line_segments.filtered(
            lambda s: s.id != t1_segment.id and s.tier_type_id.tier == '2'
            and not (exclude_debt and s.is_debt)
        )

    def consolidate_data(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year before consolidating."))
        if not self.segment1:
            raise ValidationError(_("Please set a Ministry (Segment 1) before consolidating."))

        base_domain = [
            ('company_id',     '=', self.company_id.id),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('plan_type',      '=', self.plan_type),
            ('is_debt_plan',   '=', False),
            ('segment1.is_debt', '=', False),
        ]

        # ── Tier I: this ministry's own approved plan ──────────────────────
        t1_plans = self.env['annual.cash.plan'].search(base_domain + [
            ('tier', '=', 'tier1'),
            ('segment1', '=', self.segment1.id),
            ('state', '=', 'approved'),
        ])

        # ── Tier II: every non-cancelled plan under this ministry ──────────
        t2_plans_all = self.env['annual.cash.plan'].search(base_domain + [
            ('tier', '=', 'tier2'),
            ('segment1', 'child_of', self.segment1.id),
            ('segment1', '!=', self.segment1.id),
            ('state', '!=', 'cancelled'),
        ])

        # ── Hard stop: any T2 still Pending Approval ────────────────────────
        # ACP records in Draft status are skipped and do not block consolidation.
        blocking = t2_plans_all.filtered(lambda p: p.state == 'pending_approval')
        if blocking:
            details = '\n'.join(
                "%s — %s (%s)" % (
                    p.segment1.name, p.name,
                    dict(p._fields['state'].selection).get(p.state, p.state)
                )
                for p in blocking
            )
            raise ValidationError(_(
                "The following Tier II Cash Plans must be approved (or "
                "cancelled) before Tier I consolidation can proceed:\n\n"
                "%(details)s"
            ) % {'details': details})

        approved_t2_plans = t2_plans_all.filtered(lambda p: p.state == 'approved')

        # ── Soft warning: T2 orgs with no approved plan at all ──────────────
        expected_t2_segments = self._get_expected_t2_segments()
        approved_t2_segments = approved_t2_plans.mapped('segment1')
        missing_segments = expected_t2_segments - approved_t2_segments

        if missing_segments and not self.env.context.get('force_consolidate'):
            wizard = self.env['consolidated.cash.plan.missing.t2.wizard'].create({
                'consolidated_plan_id': self.id,
                'missing_segment_ids': [(6, 0, missing_segments.ids)],
            })
            return {
                'type': 'ir.actions.act_window',
                'name': _('Missing Tier II Cash Plans'),
                'res_model': 'consolidated.cash.plan.missing.t2.wizard',
                'view_mode': 'form',
                'res_id': wizard.id,
                'target': 'new',
            }

        source_plans = t1_plans | approved_t2_plans

        if not source_plans:
            raise ValidationError(_(
                "No approved Annual Cash Plans found for:\n"
                "  Fiscal Year : %s\n"
                "  Plan Type   : %s\n"
                "  Organization    : %s\n\n"
                "Make sure the relevant Annual Cash Plans (T1 and/or T2) "
                "are in 'Approved' state."
            ) % (
                self.fiscal_year_id.name,
                dict(self._fields['plan_type'].selection).get(self.plan_type, self.plan_type),
                self.segment1.name,
            ))

        count = self._copy_lines_from_plans(source_plans)
        self.source_plan_ids = [(6, 0, source_plans.ids)]
        return count


    def _reconsolidate_before_submit(self):
        """Run Consolidate again on submit, so the plan always uses the
        current approved, active Annual Cash Plans (after an Annual Cash Plan
        revision, the old plan is archived and its revision is used). A
        Consolidated Cash Plan revision is copied with the old lines and no
        source plans, and would otherwise keep the old figures and generate
        no Monthly Cash Plan on approval."""
        for rec in self:
            # Consolidated before: missing Tier II plans were already
            # accepted, so consolidate without asking again.
            res = rec.with_context(
                force_consolidate=bool(rec.source_plan_ids)).consolidate_data()
            if isinstance(res, dict):
                raise ValidationError(_(
                    "Some Tier II organisations have no approved Annual Cash "
                    "Plan. Click Consolidate to review them before submitting."
                ))

    def _generate_monthly_cash_plans_from_sources(self):
        """Called once this Consolidated ACP passes final (Treasury) tier
        validation. Generates MCPs from the individual T1/T2 Annual Cash
        Plans that were folded into this consolidation — not from the
        consolidated lines themselves — reusing the existing per-plan
        'first month of current quarter' logic unchanged."""
        self.ensure_one()
        # Check first: every source plan must still have a quarter whose 1st
        # month has no Monthly Cash Plan. Raising rolls the approval back.
        planned = self.source_plan_ids.filtered(
            lambda p: not p._next_unplanned_quarter_first_index())
        if planned:
            raise ValidationError(_(
                "The 1st month of every quarter of Fiscal Year %(fy)s already "
                "has a Monthly Cash Plan for the following Annual Cash Plans, "
                "so this Consolidated Cash Plan cannot be approved:\n\n"
                "%(plans)s"
            ) % {
                'fy': self.fiscal_year_id.name,
                'plans': '\n'.join(
                    '%s (%s)' % (p.name, p.segment1.name) for p in planned),
            })
        for plan in self.source_plan_ids:
            # Already approved through this consolidation: the generated
            # Monthly Cash Plan is approved directly (existing ones are kept).
            mcp = plan.with_context(approve_generated_mcp=True).generate_monthly_cash_plan()
            if mcp:
                mcp.with_context(force_quarter_recompute=True)._compute_quarter_balance()
                mcp._store_quarter_figures_at_commit()
 
 
    