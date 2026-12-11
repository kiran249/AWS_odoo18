import json
from lxml import etree
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError,UserError
from odoo import api, fields, models, _


class BudgetSurrenderSavings(models.Model):
    _name = 'budget.surrender.savings'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin']
    _description = 'Budget Surrender Savings'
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
        help='Organisation (Tier 1) used to scope the surrender savings lines.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='State',
        default='draft',
        tracking=True,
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
    surrender_savings_line_ids = fields.One2many(
        'surrender.savings.line',
        'surrender_savings_id',
        string='Surrender Savings Lines',
    )
    allocation_ids = fields.One2many(
        'budget.allocation',
        'surrender_savings_id',
        string='Generated Allocations',
    )
    allocation_count = fields.Integer(
        string='Allocation Count',
        compute='_compute_allocation_count',
    )

    def action_fetch_commitment_and_procurement_values(self):
        pass

    @api.depends('allocation_ids')
    def _compute_allocation_count(self):
        for rec in self:
            rec.allocation_count = len(rec.allocation_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code(
                    'budget.surrender.savings'
                )
                vals['name'] = seq or _('New')
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        # When a record transitions into the approved state (from any
        # approval path: manual action_approve or tier validation), generate
        # the draft budget allocation(s) from the savings lines.
        if vals.get('state') == 'approved':
            self.filtered(
                lambda r: r.state == 'approved'
            )._create_allocations_from_savings()
        return res

    # ------------------------------------------------------------------
    # Allocation generation on approval
    # ------------------------------------------------------------------
    # Segment fields copied from each savings line onto the new allocation
    # input line.
    _SEGMENT_FIELDS = [f'segment{i}' for i in range(1, 11)]

    def _prepare_allocation_line_vals(self, line):
        """Build a budget.allocation.line vals dict from a savings line.

        Account budget params (allocation type / method / periodicity) are
        read from the account so the allocation line mirrors what the
        'Fetch From Distributed Budget' flow produces.
        """
        account = line.with_context(show_parent_account=True).sudo().account_id
        vals = {
            'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
            'account_id': account.id,
            'account_budget_type': account.account_budget_type,
            'account_allocation_method': account.account_allocation_method,
            'account_periodicity': account.account_periodicity,
            'allocation_percentage': account.allocation_percentage,
            'final_distributed_amount': line.final_distributed_amount,
            'savings_amount': line.amount_acceptable_for_saving,
        }
        for seg in self._SEGMENT_FIELDS:
            vals[seg] = line[seg].id if line[seg] else False
        return vals

    def _derive_period_selection(self, line, periodicity):
        """Derive month/quarter/half selection from a savings line's dates.

        Indices are counted from the fiscal year start so they match the
        budget.allocation period math (month_index 1 == fiscal year start
        month). Returns a dict of the selection field(s) to set, or {} when
        no dates / annually.
        """
        self.ensure_one()
        vals = {}
        date_from = line.date_from
        fy_start = self.fiscal_year_id.date_from
        if not date_from or not fy_start or periodicity == 'annually':
            return vals

        # Whole months elapsed between fiscal year start and From Date.
        months_elapsed = (
            (date_from.year - fy_start.year) * 12
            + (date_from.month - fy_start.month)
        )
        if months_elapsed < 0:
            months_elapsed = 0

        if periodicity == 'monthly':
            month_index = months_elapsed + 1
            if 1 <= month_index <= 12:
                vals['month_selection'] = str(month_index)
        elif periodicity == 'quarterly':
            quarter_index = (months_elapsed // 3) + 1
            if 1 <= quarter_index <= 4:
                vals['quarter_selection'] = f'q{quarter_index}'
        elif periodicity == 'semi_annually':
            half_index = (months_elapsed // 6) + 1
            if 1 <= half_index <= 2:
                vals['half_selection'] = f'h{half_index}'
        return vals

    def _apply_revised_unallocated(self, allocation, savings_line, periodicity):
        """Override the allocated line's unallocated budget from the savings
        line's revised_unallocated_budget and recompute allocated_budget_amount
        using the same formula action_allocate applies.

        Mirrors budget.allocation._allocate_period: allocated = unallocated /
        remaining_periods (uniform), or unallocated * pct% / remaining_periods
        (percentage). Savings-origin allocations have a single fresh period, so
        remaining_periods derives from the line's period index.
        """
        self.ensure_one()
        alloc = allocation.sudo()
        revised = savings_line.revised_unallocated_budget or 0.0

        # Resolve total_periods / period_index for the line's period, matching
        # the allocation period math.
        fy_start = self.fiscal_year_id.date_from
        date_from = savings_line.date_from
        months_elapsed = 0
        if date_from and fy_start:
            months_elapsed = (
                (date_from.year - fy_start.year) * 12
                + (date_from.month - fy_start.month)
            )
            if months_elapsed < 0:
                months_elapsed = 0

        if periodicity == 'monthly':
            total_periods = 12
            period_index = months_elapsed + 1
        elif periodicity == 'quarterly':
            total_periods = 4
            period_index = (months_elapsed // 3) + 1
        elif periodicity == 'semi_annually':
            total_periods = 2
            period_index = (months_elapsed // 6) + 1
        else:  # annually
            total_periods = 1
            period_index = 1

        remaining_periods = max(total_periods + 1 - period_index, 1)

        for allocated_line in alloc.allocated_line_ids:
            if alloc.allocation_method == 'percentage':
                pct = (
                    allocated_line.with_context(show_parent_account=True)
                    .sudo().account_id.allocation_percentage or 0.0
                )
                allocated_amount = (revised * pct / 100.0) / remaining_periods
            elif alloc.allocation_method == 'uniform':
                allocated_amount = revised / remaining_periods
            else:
                allocated_amount = 0.0

            allocated_line.sudo().write({
                'unallocated_budget_amount': revised,
                'allocated_budget_amount': allocated_amount,
            })
        return True

    def _create_allocations_from_savings(self):
        """Create draft budget.allocation record(s) from the savings lines.

        One allocation is created per savings line. The header method and
        periodicity are taken from the line's account budget params, and the
        month / quarter / half selection is derived from that line's From/To
        dates. Existing allocations linked to this savings record are skipped
        so re-approval does not duplicate them.
        """
        Allocation = self.env['budget.allocation'].sudo()
        for rec in self:
            if rec.allocation_ids:
                # Already generated for this record; do not duplicate.
                continue

            lines = rec.surrender_savings_line_ids.filtered(
                lambda l: l.account_id
            )
            if not lines:
                continue

            for line in lines:
                account = line.with_context(
                    show_parent_account=True
                ).sudo().account_id
                periodicity = account.account_periodicity

                allocation_vals = {
                    'fiscal_year_id': rec.fiscal_year_id.id,
                    'allocation_type': 'bu_managed',
                    'allocation_method': account.account_allocation_method
                    or False,
                    'periodicity': periodicity or False,
                    'segment1': rec.segment1.id,
                    'surrender_savings_id': rec.id,
                    'state': 'draft',
                    'allocation_line_ids': [
                        (0, 0, rec._prepare_allocation_line_vals(line)),
                    ],
                }
                # Month / quarter / half from this line's From/To dates.
                period_vals = rec._derive_period_selection(line, periodicity)
                allocation_vals.update(period_vals)
                allocation = Allocation.create(allocation_vals)

                # Auto-run allocation only when the period is fully resolved:
                # annually needs no sub-selection; every other periodicity
                # needs a valid month/quarter/half derived from the line's
                # From/To dates.
                ready_to_allocate = (
                    periodicity == 'annually' or bool(period_vals)
                )
                if ready_to_allocate:
                    allocation.action_allocate()
                    # Pull actual spent amounts onto the allocated lines.
                    allocation.action_fetch_actual_amount()

                    # action_allocate and action_fetch_actual_amount both
                    # compute already_allocated_amount from previous
                    # allocations. Per requirement, overwrite it LAST with this
                    # savings line's allocated_budget_amount so the value
                    # sticks. The unallocated / allocated figures are left as
                    # computed.
                    if allocation.allocated_line_ids:
                        allocation.allocated_line_ids.sudo().write({
                            'already_allocated_amount':
                                line.allocated_budget_amount,
                            'savings_amount':
                                line.amount_acceptable_for_saving,
                        })

                    # Feed the savings line's revised unallocated budget into
                    # the allocate math: set unallocated_budget_amount from it
                    # and recompute allocated_budget_amount with the same
                    # formula action_allocate uses (mode / remaining periods).
                    rec._apply_revised_unallocated(allocation, line, periodicity)

                    # Drive the allocation through the real tier-validation
                    # flow so it behaves exactly like a manual approval
                    # (reviews, approval history, validated banner, Restart
                    # button).
                    rec._auto_approve_allocation(allocation)

    def action_view_allocations(self):
        self.ensure_one()
        action = {
            'name': _('Budget Allocations'),
            'type': 'ir.actions.act_window',
            'res_model': 'budget.allocation',
            'domain': [('surrender_savings_id', '=', self.id)],
            'context': {'create': False},
        }
        if len(self.allocation_ids) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.allocation_ids.id,
            })
        else:
            action['view_mode'] = 'list,form'
        return action

    def _auto_approve_allocation(self, allocation):
        """Approve a savings-origin allocation through the native tier flow.

        The allocation is created in draft, then driven exactly like a manual
        approval:
          1. request_validation() creates the review records (the existing
             tier definition assigns the current user as reviewer).
          2. validate_tier() is called as the reviewer (the current user, who
             approves the savings record). This is the real OCA public method,
             so it recomputes 'validated' and shows the "Operation has been
             validated!" banner, populates Approval History, and triggers the
             approve method natively.
        A short loop handles sequential tiers. An Approval History note about
        the savings origin is added at the end.
        """
        allocation.ensure_one()
        alloc = allocation.sudo()

        # Carry the savings amount (from the single allocated line) into the
        # context so budget.lines created during action_approve pick it up.
        savings_amount = 0.0
        if alloc.allocated_line_ids:
            savings_amount = alloc.allocated_line_ids[0].savings_amount or 0.0
        alloc = alloc.with_context(savings_line_amount=savings_amount)

        # 1. Request validation: creates reviews, moves to pending_approval,
        #    logs the "Requested for Approval" history entry.
        if alloc.state == 'draft':
            alloc.request_validation()

        # 2. Call the real public validate_tier() as the reviewer (current
        #    user). Loop so sequential tiers unlock and validate in order.
        guard = 0
        while alloc.state != 'approved' and guard < 20:
            guard += 1
            pending = alloc.review_ids.filtered(
                lambda r: r.status == 'pending'
            )
            if not pending:
                break
            # validate_tier validates the current user's pending reviews and
            # recomputes the validated flag (which drives the banner).
            alloc.validate_tier()

        # 3. Safety net: only if validation did not finalise (e.g. no reviewer
        #    matched), approve explicitly so budget.lines are still created.
        if alloc.state != 'approved':
            alloc.action_approve()

        # 4. Add an Approval History row noting the savings origin.
        self._log_auto_approval_history(alloc)
        return True

    def _log_auto_approval_history(self, allocation):
        """Append a history.move entry marking the auto-approval origin."""
        self.ensure_one()
        alloc = allocation.sudo()
        if 'move_history_ids' not in alloc._fields:
            return
        existing_sequences = alloc.move_history_ids.mapped('sequence')
        next_sequence = max(existing_sequences or [0]) + 1
        comment = _(
            'This allocation was auto-approved based on Surrender Savings '
            'record %s.'
        ) % (self.name or '')
        vals = {
            'budget_allocation_id': alloc.id,
            'sequence': next_sequence,
            'description': _('Auto Approved'),
            'status': 'approved',
            'done_by': self.env.user.id,
            'validation_date': fields.Datetime.now(),
            'comment': comment,
        }
        # Only pass fields that exist on the history.move model.
        HistoryMove = self.env['history.move'].sudo()
        vals = {k: v for k, v in vals.items() if k in HistoryMove._fields}
        HistoryMove.create(vals)

    # Dynamically filters the segment columns in the embedded surrender savings
    # line list based on the company's allowed analytic plans, relabels each
    # visible segment column with its plan name, and sets a per-user
    # allowed-domain on each visible segment field. Mirrors the
    # budget.allocation / budget.distribution.t1 pattern.
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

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

            # The line's Segment 1 is scoped to the header Segment 1 and its
            # children via a parent.segment1 domain defined in the view. Collect
            # those nodes so get_views relabels them but does NOT overwrite their
            # domain with the per-user allowed-analytic domain.
            line_segment1_nodes = set()
            if view_type == 'form':
                line_segment1_nodes = set(arch.xpath(
                    "//field[@name='surrender_savings_line_ids']"
                    "//field[@name='segment1']"
                ))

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

                if node in line_segment1_nodes:
                    continue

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

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    
    
    def action_load_from_budget_lines(self):
        self.ensure_one()
    
        self.surrender_savings_line_ids.unlink()
    
        Budget = self.env['budget.budget']
    
        budget = Budget.search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state', '=', 'approved'),
        ], limit=1)
    
        if not budget:
            raise ValidationError(_(
            "No Approved budget found for the selected Fiscal Year."
        ))
    
        line_vals = []
    
        for budget_line in budget.budget_line_ids:
            
            account = budget_line.account_id.with_context(
                show_parent_account=True
            )
    
            if account.account_budget_type != 'bu_managed':
                continue
    
            
            if self.segment1:
                if not budget_line.segment1:
                    continue
    
                if budget_line.segment1.id not in self.segment1.search([
                    ('id', 'child_of', self.segment1.id)
                ]).ids:
                    continue
    
            vals = {
                'account_id': budget_line.account_id.id,
                'segment1': budget_line.segment1.id,
                'segment2': budget_line.segment2.id,
                'segment3': budget_line.segment3.id,
                'segment4': budget_line.segment4.id,
                'segment5': budget_line.segment5.id,
                'segment6': budget_line.segment6.id,
                'segment7': budget_line.segment7.id,
                'segment8': budget_line.segment8.id,
                'segment9': budget_line.segment9.id,
                'segment10': budget_line.segment10.id,
                'date_from': budget_line.date_from,
                'date_to': budget_line.date_to,
                'final_distributed_amount': budget_line.approved_amount,
                'allocated_budget_amount': budget_line.planned_amount,
                'committed_amount' : budget_line.encum or 0.0,
                'encumbrance_amount' : budget_line.commit or 0.0
            }
    
            line_vals.append((0, 0, vals))
    
        self.write({
            'surrender_savings_line_ids': line_vals,
        })
