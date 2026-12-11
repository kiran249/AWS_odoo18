from odoo import api, fields, models


class SurrenderSavingsLine(models.Model):
    _name = 'surrender.savings.line'
    _description = 'Surrender Savings Line'

    surrender_savings_id = fields.Many2one(
        'budget.surrender.savings',
        string='Budget Surrender Savings',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='surrender_savings_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='surrender_savings_id.currency_id',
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

    date_from = fields.Date(
        string='From Date',
        help='Period start used when creating the budget allocation on '
             'approval.',
    )
    date_to = fields.Date(
        string='To Date',
        help='Period end used when creating the budget allocation on '
             'approval.',
    )

    final_distributed_amount = fields.Monetary(
        string='Distributed Budget',
        currency_field='currency_id',
    )
    allocated_budget_amount = fields.Monetary(
        string='Allocated Budget',
        currency_field='currency_id',
    )
    budget_balance = fields.Monetary(
        string='Budget Balance',
        currency_field='currency_id',
        compute='_compute_savings_figures',
        store=True,
        readonly=True,
    )
    committed_amount = fields.Monetary(
        string='Commitments',
        currency_field='currency_id',
    )
    encumbrance_amount = fields.Monetary(
        string='Obligations',
        currency_field='currency_id',
    )
    actual_amount = fields.Monetary(
        string='Actual Amount',
        currency_field='currency_id',
    )
    balance_allocated_amount = fields.Monetary(
        string='Balance Allocated Budget',
        currency_field='currency_id',
        compute='_compute_savings_figures',
        store=True,
        readonly=True,
    )
    planned_procurement = fields.Monetary(
        string='Planned Procurement',
        currency_field='currency_id',
    )
    available_for_savings = fields.Monetary(
        string='Available for Savings',
        currency_field='currency_id',
        compute='_compute_savings_figures',
        store=True,
        readonly=True,
    )
    amount_proposed_for_saving = fields.Monetary(
        string='Amount proposed for Saving',
        currency_field='currency_id',
    )
    amount_acceptable_for_saving = fields.Monetary(
        string='Amount acceptable for Saving',
        currency_field='currency_id',
        compute='_compute_savings_figures',
        store=True,
        readonly=True,
    )
    updated_allocated_budget = fields.Monetary(
        string='Updated Allocated Budget',
        currency_field='currency_id',
        compute='_compute_savings_figures',
        store=True,
        readonly=True,
    )
    revised_unallocated_budget = fields.Monetary(
        string='Revised Un-Allocated Budget',
        currency_field='currency_id',
        compute='_compute_savings_figures',
        store=True,
        readonly=True,
    )

    @api.depends(
        'final_distributed_amount',
        'allocated_budget_amount',
        'committed_amount',
        'encumbrance_amount',
        'actual_amount',
        'planned_procurement',
        'amount_proposed_for_saving',
    )
    def _compute_savings_figures(self):
        for line in self:
            distributed = line.final_distributed_amount or 0.0
            allocated = line.allocated_budget_amount or 0.0
            committed = line.committed_amount or 0.0
            encumbrance = line.encumbrance_amount or 0.0
            actual = line.actual_amount or 0.0
            planned_procurement = line.planned_procurement or 0.0
            proposed = line.amount_proposed_for_saving or 0.0

            # 1. Budget Balance = Distributed Budget - Allocated Budget
            line.budget_balance = distributed - allocated

            # 2. Balance on Allocated Budget =
            #    Allocated Budget - (Committed Amt + Encumbrance Amt + Actual Amt)
            balance_allocated = allocated - (committed + encumbrance + actual)
            line.balance_allocated_amount = balance_allocated

            # 3. Available for Savings =
            #    Balance on Allocated Budget - Planned Procurement
            available = balance_allocated - planned_procurement
            line.available_for_savings = available

            # 4. Amount acceptable for Saving =
            #    min(Available for Savings, Amount proposed for Saving)
            acceptable = min(available, proposed)
            line.amount_acceptable_for_saving = acceptable

            # 5. Updated Allocated Budget =
            #    Allocated Budget - Amount acceptable for Saving
            updated_allocated = allocated - acceptable
            line.updated_allocated_budget = updated_allocated

            # 6. Revised Un-Allocated Budget =
            #    Distributed Budget - Updated Allocated Budget
            line.revised_unallocated_budget = distributed - updated_allocated

    # Segment fields that participate in the allocated.line match. The match
    # uses whatever combination of segments the user has filled on this line.
    _SEGMENT_FIELDS = [f'segment{i}' for i in range(1, 11)]

    # def _find_latest_allocated_line(self):
    #     """Return the best-matching allocated.line for this surrender line.
    #
    #     Match keys: the header fiscal year, the selected account, and every
    #     segment the user has filled on this line (matched against the same
    #     segmentN on the allocated line). Preference order:
    #       1. latest (most recently created) line whose allocation is approved
    #       2. otherwise the latest line regardless of allocation state
    #     """
    #     self.ensure_one()
    #     account = self.account_id
    #     if not account:
    #         return self.env['allocated.line']
    #
    #     fiscal_year = self.surrender_savings_id.fiscal_year_id
    #
    #     domain = [('account_id', '=', account.id)]
    #     if fiscal_year:
    #         domain.append(
    #             ('allocation_id.fiscal_year_id', '=', fiscal_year.id)
    #         )
    #     for seg in self._SEGMENT_FIELDS:
    #         value = self[seg]
    #         if value:
    #             domain.append((seg, '=', value.id))
    #
    #     AllocatedLine = self.env['allocated.line'].sudo()
    #
    #     # Latest approved match first.
    #     approved = AllocatedLine.search(
    #         domain + [('allocation_id.state', '=', 'approved')],
    #         order='id desc',
    #         limit=1,
    #     )
    #     if approved:
    #         return approved
    #
    #     # Fallback: latest match regardless of state.
    #     return AllocatedLine.search(domain, order='id desc', limit=1)
    
    
    def _find_latest_budget_line(self):
        """Return the latest matching budget.lines record."""
    
        self.ensure_one()
    
        if not self.account_id:
            return self.env['budget.lines']
    
        fiscal_year = self.surrender_savings_id.fiscal_year_id
    
        domain = [
            ('account_id', '=', self.account_id.id),
        ]
    
        if fiscal_year:
            domain.append(
                ('budget_id.fiscal_year_id', '=', fiscal_year.id)
            )
    
       
        for seg in self._SEGMENT_FIELDS:
            if self[seg]:
                domain.append((seg, '=', self[seg].id))
    
        return self.env['budget.lines'].sudo().search(
            domain,
            order='id desc',
            limit=1,
        )

    # @api.onchange('account_id')
    # def _onchange_account_id_fetch_figures(self):
    #     for line in self:
    #         if not line.account_id:
    #             continue
    #
    #         matched = line.with_context(
    #             show_parent_account=True
    #         )._find_latest_allocated_line()
    #         if not matched:
    #             line.final_distributed_amount = 0.0
    #             line.allocated_budget_amount = 0.0
    #             continue
    #
    #         is_approved = matched.allocation_id.state == 'approved'
    #
    #         line.final_distributed_amount = matched.final_distributed_amount
    #         if is_approved:
    #             # Approved: already allocated + this period's allocated amount.
    #             line.allocated_budget_amount = (
    #                 (matched.already_allocated_amount or 0.0)
    #                 + (matched.allocated_budget_amount or 0.0)
    #             )
    #         else:
    #             # Not approved: only the already allocated amount.
    #             line.allocated_budget_amount = (
    #                 matched.already_allocated_amount or 0.0
    #             )
    
    # @api.onchange('account_id')
    # def _onchange_account_id_fetch_figures(self):
    #     for line in self:
    #         if not line.account_id:
    #             continue
    #
    #         matched = line.with_context(
    #             show_parent_account=True
    #         )._find_latest_budget_line()
    #
    #         if not matched:
    #             line.final_distributed_amount = 0.0
    #             line.allocated_budget_amount = 0.0
    #             line.committed_amount = 0.0
    #             line.encumbrance_amount = 0.0
    #             continue
    #
    #         line.final_distributed_amount = matched.approved_amount or 0.0
    #         line.allocated_budget_amount = matched.planned_amount or 0.0
    #         line.committed_amount = matched.commit or 0.0
    #         line.encumbrance_amount = matched.encum or 0.0
