import json
from lxml import etree

from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


class BudgetAllocation(models.Model):
    _name = 'budget.allocation'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Budget Allocation'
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
    allocation_type = fields.Selection(
        selection=[
            ('global', 'Global'),
            ('centrally_managed', 'Centrally Managed'),
            ('bu_managed', 'Budget Unit Managed'),
        ],
        string='Allocation Type',
        required=True,
    )
    allocation_method = fields.Selection(
        selection=[
            ('uniform', 'Uniform'),
            ('percentage', 'Percentage'),
            ('manual', 'Manual'),
        ],
        string='Allocation Method',
    )
    periodicity = fields.Selection(
        selection=[
            ('annually', 'Annually'),
            ('semi_annually', 'Semi-Annually'),
            ('quarterly', 'Quarterly'),
            ('monthly', 'Monthly'),
        ],
        string='Periodicity',
    )

    half_selection = fields.Selection([
        ('h1', '1st Half'),
        ('h2', '2nd Half'),
    ], string='Half Year')

    quarter_selection = fields.Selection([
        ('q1', 'Quarter 1'),
        ('q2', 'Quarter 2'),
        ('q3', 'Quarter 3'),
        ('q4', 'Quarter 4'),
    ], string='Quarter')

    month_selection = fields.Selection([
        ('1', 'Month 1'),
        ('2', 'Month 2'),
        ('3', 'Month 3'),
        ('4', 'Month 4'),
        ('5', 'Month 5'),
        ('6', 'Month 6'),
        ('7', 'Month 7'),
        ('8', 'Month 8'),
        ('9', 'Month 9'),
        ('10', 'Month 10'),
        ('11', 'Month 11'),
        ('12', 'Month 12'),
    ], string='Month')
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
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1',
        help='Organisation (Tier 1) used to filter the distributed budget '
             'lines when the Allocation Type is Budget Unit Managed.',
    )
    allocation_line_ids = fields.One2many(
        'budget.allocation.line',
        'allocation_id',
        string='Allocation Lines',
    )

    allocated_line_ids = fields.One2many(
        'allocated.line',
        'allocation_id',
        string='Allocated Lines',
    )

    # factor = fields.Float(
    # string='Factor',
    # default=1.0,
    # help='Multiplier applied to the monthly allocated amount. '
    #      'E.g. 1.5 means each month gets 1.5x the standard 1/12 share.',
    # )
    active = fields.Boolean(default=True)


    @api.onchange('allocation_type')
    def onchange_allocation_type(self):
        for rec in self:
            if rec.allocation_type == 'global':
                rec.allocation_method = 'uniform'
                rec.periodicity = 'annually'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code(
                    'budget.allocation'
                )
                vals['name'] = seq or _('New')
        return super().create(vals_list)

    @api.constrains('allocation_type', 'periodicity')
    def _check_global_periodicity(self):
        for rec in self:
            if (
                rec.allocation_type == 'global'
                and rec.periodicity
                and rec.periodicity != 'annually'
            ):
                raise ValidationError(_(
                    'When Allocation Type is Global, Periodicity must be '
                    'Annually.'
                ))
    #-----------------------------------------------------------------------
    # Global allocation
    #-----------------------------------------------------------------------
    def _allocate_global(self):
        vals_list = []

        for line in self.allocation_line_ids:
            vals_list.append({
                'allocation_id': self.id,
                'distribution_line_id': line.distribution_line_id.id,
                'start_period': self.fiscal_year_id.date_from,
                'end_period': self.fiscal_year_id.date_to,
                'segment1': line.segment1.id,
                'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.with_context(show_parent_account=True).sudo().account_id.id,
                'account_budget_type': line.account_budget_type,
                'account_allocation_method': line.account_allocation_method,
                'account_periodicity': line.account_periodicity,
                'final_distributed_amount': line.final_distributed_amount,
                'already_allocated_amount': line.already_allocated_amount,
                'actual_spent_amount': line.actual_spent_amount,
                'unallocated_budget_amount': line.unallocated_budget_amount,
                'allocated_budget_amount': line.allocated_budget_amount,
            })

        self.env['allocated.line'].create(vals_list)

    #--------------------------------------------------------------------------------


    #-----------------------------------------------------------------------
    #Central Uniform
    #-----------------------------------------------------------------------
    #Actual fetch button function
    def action_fetch_actual_amount(self):
        self.ensure_one()

        segment_fields = [
            f'segment{i}'
            for i in range(1, 11)
        ]

        for allocated_line in self.allocated_line_ids:

            line = self.allocation_line_ids.filtered(
                lambda l:
                    l.with_context(
                        show_parent_account=True
                    ).sudo().account_id.id
                    == allocated_line.account_id.id
                    and l.budget_ceiling_type_id.id
                    == allocated_line.budget_ceiling_type_id.id
                    and l.segment1.id == allocated_line.segment1.id
                    and l.segment2.id == allocated_line.segment2.id
                    and l.segment3.id == allocated_line.segment3.id
                    and l.segment4.id == allocated_line.segment4.id
                    and l.segment5.id == allocated_line.segment5.id
                    and l.segment6.id == allocated_line.segment6.id
                    and l.segment7.id == allocated_line.segment7.id
                    and l.segment8.id == allocated_line.segment8.id
                    and l.segment9.id == allocated_line.segment9.id
                    and l.segment10.id == allocated_line.segment10.id
            )[:1]

            if not line:
                continue

            previous_period_end = (
                allocated_line.start_period
                - relativedelta(days=1)
            )

            actual_spent_amount = (
                self._fetch_actual_spent_till_previous_month(
                    line,
                    segment_fields,
                    previous_period_end,
                )
            )

            previous_allocations = (
                self._get_previous_allocations(line)
            )

            already_allocated_amount = sum(
                previous_allocations.mapped(
                    'allocated_budget_amount'
                )
            )

            same_period_allocations = (
                previous_allocations.filtered(
                    lambda a:
                        a.start_period
                        == allocated_line.start_period
                        and a.end_period
                        == allocated_line.end_period
                )
            )

            if same_period_allocations:
                unallocated_amount = (
                    line.final_distributed_amount
                    - already_allocated_amount
                )
            else:
                unallocated_amount = (
                    line.final_distributed_amount
                    - actual_spent_amount
                )

            if self.periodicity == 'monthly':
                total_periods = 12

                period_index = (
                    (
                        allocated_line.start_period.year
                        - self.fiscal_year_id.date_from.year
                    ) * 12
                    + allocated_line.start_period.month
                    - self.fiscal_year_id.date_from.month
                    + 1
                )

            elif self.periodicity == 'quarterly':
                total_periods = 4

                period_index = (
                    (
                        (
                            allocated_line.start_period.year
                            - self.fiscal_year_id.date_from.year
                        ) * 12
                        + allocated_line.start_period.month
                        - self.fiscal_year_id.date_from.month
                    ) // 3
                ) + 1

            elif self.periodicity == 'semi_annually':
                total_periods = 2

                period_index = (
                    (
                        (
                            allocated_line.start_period.year
                            - self.fiscal_year_id.date_from.year
                        ) * 12
                        + allocated_line.start_period.month
                        - self.fiscal_year_id.date_from.month
                    ) // 6
                ) + 1

            else:  # annually
                total_periods = 1
                period_index = 1

            remaining_periods = max(
                total_periods + 1 - period_index,
                1,
            )

            current_percentage = 0.0
            if self.allocation_method == 'percentage' and line.final_distributed_amount > 0:
                current_percentage = (
                        line.with_context(
                            show_parent_account=True
                        ).sudo().account_id.allocation_percentage
                        or 0.0
                )
                prior_percentage = sum(
                    previous_allocations.mapped('applied_percentage')
                )
                remaining_fraction = (100.0 - prior_percentage) / 100.0
                if remaining_fraction <= 0:
                    remaining_fraction = 1.0
                allocated_amount = (
                        unallocated_amount
                        * (current_percentage / 100.0)
                        / remaining_fraction
                )
            elif self.allocation_method == 'uniform':
                allocated_amount = (
                    unallocated_amount
                    / remaining_periods
                )

            else:
                allocated_amount = 0.0

            allocated_line.write({
                'actual_spent_amount': actual_spent_amount,
                'already_allocated_amount': already_allocated_amount,
                'unallocated_budget_amount': unallocated_amount,
                'allocated_budget_amount': allocated_amount,
                'applied_percentage': current_percentage,
            })


    def _fetch_actual_spent_till_previous_month(
        self,
        line,
        segment_fields,
        previous_month_end,
    ): 
        account = line.with_context(show_parent_account=True).sudo().account_id
        print("-----------------------account---------------------------", account,self.fiscal_year_id.date_from,previous_month_end)
        domain = [
            ('move_line_id', '!=', False),
            ('before_budget_approval', '!=', True),
            ('general_account_id', '=',account.id),
            ('amount', '<', 0),
            ('is_commitment', '!=', True),
            ('date', '>=', self.fiscal_year_id.date_from),
            ('date', '<=', previous_month_end),
        ]

        for fname in segment_fields:
            seg = line[fname]
            if seg:
                domain.append(
                    (f'move_line_id.move_id.{fname}', '=', seg.id)
                )

        analytic_items = self.env[
            'account.analytic.line'
        ].search(domain)

        return abs(sum(analytic_items.mapped('amount')))

    def _get_previous_allocations(self, line):
        allocation_domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('allocation_type', '=', self.allocation_type),
            ('allocation_method', '=', self.allocation_method),
            ('periodicity', '=', self.periodicity),
            ('id', '!=', self.id),
        ]

        if self.segment1:
            allocation_domain.append(
                ('segment1', '=', self.segment1.id)
            )

        allocations = self.env[
            'budget.allocation'
        ].search(allocation_domain)

        allocated_lines = allocations.mapped(
            'allocated_line_ids'
        )
        account_id = line.with_context(show_parent_account=True).sudo().account_id.id


        allocated_lines = allocated_lines.filtered(
            lambda l:l.with_context(show_parent_account=True).sudo().account_id.id == account_id
                and l.budget_ceiling_type_id.id
                == line.budget_ceiling_type_id.id
                and l.segment1.id == line.segment1.id
                and l.segment2.id == line.segment2.id
                and l.segment3.id == line.segment3.id
                and l.segment4.id == line.segment4.id
                and l.segment5.id == line.segment5.id
                and l.segment6.id == line.segment6.id
                and l.segment7.id == line.segment7.id
                and l.segment8.id == line.segment8.id
                and l.segment9.id == line.segment9.id
                and l.segment10.id == line.segment10.id
        )

        return allocated_lines
    

    def _allocate_period(self,period_start,period_end,period_index,total_periods,mode='uniform',):
        self.ensure_one()
        if self.state == 'approved':
            raise ValidationError(
                _("Allocation is not allowed once the record is approved.")
            )
        existing_allocations = self.env['allocated.line'].search([
            ('allocation_id', '=', self.id),
            ('start_period', '=', period_start),
            ('end_period', '=', period_end),
        ])

        if existing_allocations:
            existing_allocations.unlink()
        segment_fields = [
            f'segment{i}'
            for i in range(1, 11)
        ]
        previous_period_end = (
            period_start - relativedelta(days=1)
        )
        vals_list = []
        for line in self.allocation_line_ids:
            previous_allocations = (
                self._get_previous_allocations(line)
            )
            already_allocated_amount = sum(
                previous_allocations.mapped(
                    'allocated_budget_amount'
                )
            )
            if period_index == 1:
                actual_spent_amount = 0.0
            else:
                actual_spent_amount = (
                    self._fetch_actual_spent_till_previous_month(
                        line,
                        segment_fields,
                        previous_period_end,))
            same_period_allocations = (
                previous_allocations.filtered(
                    lambda a:
                        a.start_period == period_start
                        and a.end_period == period_end))

            if same_period_allocations:
                unallocated_amount = (
                    line.final_distributed_amount
                    - already_allocated_amount
                )
            else:
                unallocated_amount = (
                    line.final_distributed_amount
                    - actual_spent_amount
                )

            remaining_periods = max(total_periods + 1 - period_index,1,)
            current_percentage = 0.0
            if mode == 'percentage' and line.final_distributed_amount > 0:
                current_percentage = (
                        line.with_context(show_parent_account=True)
                        .sudo()
                        .account_id
                        .allocation_percentage or 0.0
                )
                prior_percentage = sum(
                    previous_allocations.mapped('applied_percentage')
                )
                remaining_fraction = (100.0 - prior_percentage) / 100.0
                if remaining_fraction <= 0:
                    remaining_fraction = 1.0
                allocated_amount = (
                        unallocated_amount
                        * (current_percentage / 100.0)
                        / remaining_fraction
                )

            elif mode == 'uniform':
                line.with_context(show_parent_account=True).sudo().account_id.allocation_percentage
                allocated_amount = (
                    unallocated_amount
                    / remaining_periods
                )

            elif mode == 'manual':
                line.with_context(show_parent_account=True).sudo().account_id.allocation_percentage
                allocated_amount = 0
            else:
                allocated_amount = 0.0

            # if self.periodicity == 'monthly' and self.factor:
            #     allocated_amount = allocated_amount * self.factor

            vals_list.append({
                'allocation_id': self.id,
                'distribution_line_id':line.distribution_line_id.id,
                'start_period': period_start,
                'end_period': period_end,
                'segment1': line.segment1.id,
                'budget_ceiling_type_id':line.budget_ceiling_type_id.id,
                'segment2': line.segment2.id,
                'segment3': line.segment3.id,
                'segment4': line.segment4.id,
                'segment5': line.segment5.id,
                'segment6': line.segment6.id,
                'segment7': line.segment7.id,
                'segment8': line.segment8.id,
                'segment9': line.segment9.id,
                'segment10': line.segment10.id,
                'account_id': line.with_context(
                        show_parent_account=True
                    ).sudo().account_id.id,
                'account_budget_type':line.account_budget_type,
                'account_allocation_method':line.account_allocation_method,
                'account_periodicity':line.account_periodicity,
                'final_distributed_amount':line.final_distributed_amount,
                'already_allocated_amount':already_allocated_amount,
                'actual_spent_amount':actual_spent_amount,
                'allocated_budget_amount':allocated_amount,
                'unallocated_budget_amount': unallocated_amount,
                'applied_percentage': current_percentage,
            })

        if vals_list:
            # Elevated create: some account_id targets (e.g. restricted
            # view/parent accounts) are blocked by a record rule, so a
            # non-sudo create raises an Access Error when the ORM validates
            # read access to the account.account target. Mirrors
            # _allocate_global, which already sudo-creates.
            self.env['allocated.line'].create(
                vals_list
            )

    #MONTH

    def _allocate_month(self, mode):
        month_index = int(self.month_selection)

        period_start = (self.fiscal_year_id.date_from + relativedelta(months=month_index - 1))
        period_end = (period_start + relativedelta(months=1, days=-1))
        self._allocate_period(period_start,period_end,month_index,12,mode,)

    #Quarterly

    def _allocate_quarter(self, mode):
        quarter_index = int(self.quarter_selection.replace('q', ''))
        period_start = (self.fiscal_year_id.date_from + relativedelta(months=(quarter_index - 1) * 3))
        period_end = (period_start + relativedelta(months=3, days=-1))
        self._allocate_period(period_start, period_end, quarter_index, 4, mode)

    # Semi-Annually
    def _allocate_semi(self, mode):
        semi_index = int(self.half_selection.replace('h', ''))
        period_start = (self.fiscal_year_id.date_from + relativedelta(months=(semi_index - 1) * 6))
        period_end = (period_start + relativedelta(months=6, days=-1))
        self._allocate_period(period_start, period_end, semi_index, 2, mode)

    # Annually
    def _allocate_annual(self, mode):
        self._allocate_period(self.fiscal_year_id.date_from, self.fiscal_year_id.date_to, 1, 1, mode)

    def action_allocate(self):
        self.ensure_one()

        if self.periodicity == 'monthly':
            self._allocate_month(
                self.allocation_method
            )

        elif self.periodicity == 'quarterly':
            self._allocate_quarter(
                self.allocation_method
            )

        elif self.periodicity == 'semi_annually':
            self._allocate_semi(
                self.allocation_method
            )

        elif self.periodicity == 'annually':
            self._allocate_annual(
                self.allocation_method
            )
    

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
                line_segment1_nodes = (
                    set(arch.xpath(
                        "//field[@name='allocation_line_ids']//field[@name='segment1']"
                    ))
                    |
                    set(arch.xpath(
                        "//field[@name='allocated_line_ids']//field[@name='segment1']"
                    ))
                )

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
                    node.set('domain', "[('id', 'child_of', parent.segment1)]")
                    continue

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field,
                    self.env['account.analytic.account'],
                )

                if allowed_values:
                    node.set(
                        'domain',
                        f"[('id','child_of',{allowed_values.ids}),"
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

    def action_fetch_distributed_budget(self):
        self.ensure_one()

        # Allocation Type is mandatory to fetch.
        if not self.allocation_type:
            raise ValidationError(_(
                'Allocation Type is required to fetch the distributed budget.'
            ))
        if self.allocation_type == 'bu_managed' and not self.segment1:
            raise ValidationError(_(
                'Please select an Organisation to fetch the distributed '
                'budget.'
            ))

        # account.account access runs with show_parent_account so restricted
        # (view/parent) accounts resolve correctly.
        self = self.with_context(show_parent_account=True)

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        # Only real distribution lines (revenue / expenditure). Orphan lines
        # without a line_type are excluded so they don't appear as duplicates.
        # Segment 1 narrows the result only for Budget Unit Managed.
        line_domain = [
            ('distribution_id.fiscal_year_id', '=', self.fiscal_year_id.id),
            ('distribution_id.state', '=', 'approved'),
            ('distribution_id.active', '=', True), 
            ('line_type', 'in', ['income', 'expense']),
        ]
        if self.allocation_type == 'bu_managed' and self.segment1:
            line_domain.append(('segment1', 'child_of', self.segment1.id))

        t1_lines = self.env['budget.distribution.t1.line'].search(line_domain)

        # Batch-read every account's budget parameters once (elevated, since a
        # few accounts may be restricted by a record rule) to avoid a per-line
        # DB hit inside the loop.
        accounts = (t1_lines.with_context(show_parent_account=True).mapped('account_id').sudo())        
        account_params = {
            account.id: (
                account.account_budget_allocation_status,
                account.account_budget_type,
                account.account_allocation_method,
                account.account_periodicity,
            )
            for account in accounts
        }

        self.allocation_line_ids.unlink()
        self.allocated_line_ids.unlink()


        seen_keys = set()
        line_vals = []
        for line in t1_lines:
            account_id = (line.with_context(show_parent_account=True).sudo().account_id.id)
            params = account_params.get(account_id)
            if not params:
                continue
            status, budget_type, method, periodicity = params

            if status != 'active':
                continue
            if budget_type != self.allocation_type:
                continue
            if self.periodicity and periodicity != self.periodicity:
                continue
            if self.allocation_method and method != self.allocation_method:
                continue

            # Skip duplicate distribution lines: the same account + ceiling
            # type + segments within one distribution and line type maps to a
            # single allocation line.
            account_id = (line.with_context(show_parent_account=True).sudo().account_id.id)
            key = (
                line.distribution_id.id,
                line.line_type,
                account_id,
                line.budget_ceiling_type_id.id,
                tuple(line[f].id for f in segment_fields),
            )
            if key in seen_keys:
                continue
            seen_keys.add(key)

            vals = {
                'allocation_id': self.id,
                'distribution_line_id': line.id,
                'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                'account_id': line.with_context(
                        show_parent_account=True
                    ).sudo().account_id.id,
                'account_budget_type': budget_type,
                'account_allocation_method': method,
                'account_periodicity': periodicity,
                'allocation_percentage': line.with_context(
                        show_parent_account=True
                    ).sudo().account_id.allocation_percentage,
                'final_distributed_amount': line.revised_distribution,
                'actual_spent_amount': line.advance_spent,
            }
            for field_name in segment_fields:
                vals[field_name] = (
                    line[field_name].id if line[field_name] else False
                )

            line_vals.append(vals)

        if not line_vals:
            raise ValidationError(_(
                'No distributed budget found for the selected combination.'
            ))
        self.env['budget.allocation.line'].create(line_vals)

        self._apply_annual_allocation()

    def _apply_annual_allocation(self):
        self.ensure_one()
        # Global is always annually.
        if self.allocation_type == 'global':
            self.periodicity = 'annually'
        # When the periodicity is Annually, the final distributed amount is
        # allocated directly, irrespective of the allocation type.
        if self.periodicity == 'annually':
            for line in self.allocation_line_ids:
                line.allocated_budget_amount = line.final_distributed_amount

    def _compute_commitment_and_procurement(self, line, segment_fields):
        """Given a line (either an allocation.line or allocated.line record,
        both of which expose account_id/segmentN/budget_ceiling_type_id),
        return (commitment_amount, planned_procurement_amount)."""

        BudgetLine = self.env['budget.lines']
        ProcurementPlan = self.env['procurement.plan']

        account = line.with_context(
            show_parent_account=True
        ).sudo().account_id

        # ---- Commitment / Obligations ----
        commitment_amount = 0.0
        if account:
            domain = [
                ('budget_id.fiscal_year_id', '=', self.fiscal_year_id.id),
                ('budget_id.state', '=', 'approved'),
                ('account_id', '=', account.id),
            ]
            for fname in segment_fields:
                seg = line[fname]
                domain.append((fname, '=', seg.id if seg else False))

            budget_lines = BudgetLine.search(domain)
            commitment_amount = sum(budget_lines.mapped('encum'))

        # ---- Planned Procurement ----
        planned_procurement_amount = 0.0

        if line.segment1 and account:
            procurement_plan = ProcurementPlan.search([
                ('fiscal_year', '=', self.fiscal_year_id.id),
                ('segment1', '=', line.segment1.id),
                ('state', '=', 'approved'),
            ], limit=1)

            if procurement_plan:
                account_ids = self.env['account.account'].search([
                    ('id', 'child_of', account.id)
                ]).ids

                ceiling_type = line.budget_ceiling_type_id.type

                for procurement_line in procurement_plan.line_ids:

                    # Capital Expenditure -> only project-related lines,
                    # everything else -> only non-project-related lines
                    if ceiling_type == 'capital_expenditure':
                        if not procurement_line.project_ref_id:
                            continue
                    else:
                        if procurement_line.project_ref_id:
                            continue

                    if procurement_line.budget_code_id.id not in account_ids:
                        continue

                    # Exact match on the full segment combination
                    segments_match = all(
                        procurement_line[fname].id == (line[fname].id or False)
                        for fname in segment_fields
                    )
                    if not segments_match:
                        continue

                    planned_procurement_amount += (
                        procurement_line.estimated_amounts or 0.0
                    )

        return commitment_amount, planned_procurement_amount


    def action_fetch_commitments_planned_procurements(self):
        self.ensure_one()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        for allocation_line in self.allocation_line_ids:
            commitment_amount, planned_procurement_amount = (
                self._compute_commitment_and_procurement(
                    allocation_line, segment_fields
                )
            )
            allocation_line.write({
                'commitment': commitment_amount,
                'planned_procurement': planned_procurement_amount,
            })

        for allocated_line in self.allocated_line_ids:
            commitment_amount, planned_procurement_amount = (
                self._compute_commitment_and_procurement(
                    allocated_line, segment_fields
                )
            )
            allocated_line.write({
                'commitment': commitment_amount,
                'planned_procurement': planned_procurement_amount,
            })

        return True


class BudgetAllocationLine(models.Model):
    _name = 'budget.allocation.line'
    _description = 'Budget Allocation Line'

    allocation_id = fields.Many2one(
        'budget.allocation',
        string='Budget Allocation',
        ondelete='cascade',
        required=True,
    )
    distribution_line_id = fields.Many2one(
        'budget.distribution.t1.line',
        string='Distribution Line',
    )
    company_id = fields.Many2one(
        related='allocation_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='allocation_id.currency_id',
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
    account_budget_type = fields.Selection(
        selection=[
            ('global', 'Global'),
            ('centrally_managed', 'Centrally Managed'),
            ('bu_managed', 'Budget Unit Managed'),
        ],
        string='Allocation Type',
        readonly=True,
    )
    account_allocation_method = fields.Selection(
        selection=[
            ('uniform', 'Uniform'),
            ('percentage', 'Percentage'),
            ('manual', 'Manual'),
        ],
        string='Allocation Method',
        readonly=True,
    )
    account_periodicity = fields.Selection(
        selection=[
            ('annually', 'Annually'),
            ('semi_annually', 'Semi-Annually'),
            ('quarterly', 'Quarterly'),
            ('monthly', 'Monthly'),
        ],
        string='Periodicity',
        readonly=True,
    )
    allocation_percentage = fields.Float(
        string='Allocation Percentage',
        digits=(16, 2),
        help='Percentage of the budget allocated to this account.',
    )
    final_distributed_amount = fields.Monetary(
        string='Final Distributed Amount',
        currency_field='currency_id',
    )
    already_allocated_amount = fields.Monetary(
        string='Already Allocated Amount',
        currency_field='currency_id',
    )
    actual_spent_amount = fields.Monetary(
        string='Actual Spent on Period',
        currency_field='currency_id',
    )
    unallocated_budget_amount = fields.Monetary(
        string='Un-Allocated Budget Amount',
        currency_field='currency_id',
    )
    allocated_budget_amount = fields.Monetary(
        string='Allocated Budget Amount',
        currency_field='currency_id',
    )

    commitment = fields.Monetary(
        string="Commitment",
        currency_field='currency_id',
    )

    planned_procurement = fields.Monetary(
        currency_field='currency_id',
    )

    