import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class AllocatedLine(models.Model):
    _name = 'allocated.line'
    _description = 'Allocated Line'

    allocation_id = fields.Many2one(
        'budget.allocation',
        required=True,
        ondelete='cascade',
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

    segment1 = fields.Many2one('account.analytic.account')
    budget_ceiling_type_id = fields.Many2one('budget.ceiling.type')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    account_id = fields.Many2one(
        'account.account',
        context={'show_parent_account': True},
    )
    # account_chapter_id=fields.Many2one(related="account_id.chapter_group_id",string="Group")
    # account_sub_chapter_id=fields.Many2one(related="account_id.account_chapter_id",string="Sub Group")

    account_chapter_id = fields.Many2one(
        comodel_name='account.chapter',
        string="Group",
        compute='_compute_account_groups',
        store=False,
    )

    account_sub_chapter_id = fields.Many2one(
        comodel_name='account.chapter',
        string="Sub Group",
        compute='_compute_account_groups',
        store=False,
    )

    # @api.constrains('allocated_budget_amount')
    # def _check_allocated_budget_amount(self):
    #     for rec in self:
    #         if rec.allocated_budget_amount > rec.final_distributed_amount:
    #             raise ValidationError(_("Allocated Budget Amount should be more than final distributed amount"))

    # @api.depends('account_id')
    # def _compute_account_groups(self):
    #     for rec in self:
    #         account = rec.account_id.with_context(
    #             show_parent_account=True
    #         )

    #         rec.account_chapter_id = account.chapter_group_id
    #         rec.account_sub_chapter_id = account.account_chapter_id

    account_budget_type = fields.Selection([
        ('global', 'Global'),
        ('centrally_managed', 'Centrally Managed'),
        ('bu_managed', 'Budget Unit Managed'),
    ])

    account_allocation_method = fields.Selection([
        ('uniform', 'Uniform'),
        ('percentage', 'Percentage'),
        ('manual', 'Manual'),
    ])

    allocation_percentage = fields.Float(
        string='Allocation Percentage',
        related='account_id.allocation_percentage',
        store=True,
        digits=(16, 2),
        help='Percentage of the budget allocated to this account.',
    )

    applied_percentage = fields.Float(
        string='Applied Percentage',
        digits=(16, 2),
        help='Percentage actually used when this period was allocated '
             '(snapshot, not affected by later account changes).',
    )

    account_periodicity = fields.Selection([
        ('annually', 'Annually'),
        ('semi_annually', 'Semi-Annually'),
        ('quarterly', 'Quarterly'),
        ('monthly', 'Monthly'),
    ])

    final_distributed_amount = fields.Monetary(
        currency_field='currency_id',
    )

    already_allocated_amount = fields.Monetary(
        currency_field='currency_id',
    )

    actual_spent_amount = fields.Monetary(
        currency_field='currency_id',
    )

    unallocated_budget_amount = fields.Monetary(
        currency_field='currency_id',
    )

    allocated_budget_amount = fields.Monetary(
        currency_field='currency_id',
    )
    
    start_period = fields.Date(
        string='Start Period',
    )

    end_period = fields.Date(
        string='End Period',
    )

    commitment = fields.Monetary(
        currency_field='currency_id',string="Commitment"
    )

    planned_procurement = fields.Monetary(
        currency_field='currency_id',
    )

    account_display = fields.Char(string='Account', compute='_compute_account_display')
    remaining_percentage = fields.Float(string='Remaining Percentage',
        compute='_compute_remaining_percentage', digits=(16, 2))

    @api.depends('account_id')
    def _compute_account_groups(self):
        for rec in self:
            account = rec.account_id.with_context(
                show_parent_account=True
            )
            rec.account_chapter_id = account.chapter_group_id
            rec.account_sub_chapter_id = account.account_chapter_id

    @api.depends('account_id')
    def _compute_account_display(self):
        for rec in self:
            account = rec.account_id.with_context(show_parent_account=True).sudo()
            code = account.code or ''
            name = account.name or ''
            rec.account_display = f"{code} {name}".strip() or False

    def _account_group_key(self):
        """One account/ceiling/segment combination."""
        self.ensure_one()
        return (
            self.sudo().account_id.id,
            self.budget_ceiling_type_id.id,
            tuple(self[f'segment{i}'].id for i in range(1, 11)),
        )

    def _prior_applied_percentage(self):
        """Sum of applied_percentage from APPROVED allocation records (other
        periods) that share this line's account/ceiling/segment grouping.
        Excludes the current line's own allocation record."""
        self.ensure_one()
        allocation = self.allocation_id
        key = self._account_group_key()

        alloc_domain = [
            ('fiscal_year_id', '=', allocation.fiscal_year_id.id),
            ('allocation_type', '=', allocation.allocation_type),
            ('allocation_method', '=', allocation.allocation_method),
            ('periodicity', '=', allocation.periodicity),
            ('state', '=', 'approved'),
            ('id', '!=', allocation.id),
        ]
        if allocation.segment1:
            alloc_domain.append(('segment1', '=', allocation.segment1.id))

        prior_lines = self.env['budget.allocation'].sudo().search(
            alloc_domain
        ).mapped('allocated_line_ids')

        total = 0.0
        for other in prior_lines:
            if other._account_group_key() == key:
                total += other.applied_percentage or 0.0
        return total

    @api.depends('applied_percentage', 'account_id', 'budget_ceiling_type_id',
                 'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
                 'segment6', 'segment7', 'segment8', 'segment9', 'segment10')
    def _compute_remaining_percentage(self):
        for rec in self:
            prior = rec._prior_applied_percentage()
            rec.remaining_percentage = max(100.0 - prior, 0.0)

    @api.constrains('applied_percentage', 'allocated_budget_amount', 'final_distributed_amount')
    def _check_allocation_limits(self):
        for rec in self:
            # 1) Percentage: this period's applied % must fit within what is
            #    left after already-approved periods (total across periods
            #    cannot exceed 100%).
            if rec.applied_percentage < 0:
                raise ValidationError(_('Applied Percentage cannot be negative.'))

            prior = rec._prior_applied_percentage()
            remaining = 100.0 - prior
            if rec.applied_percentage > remaining + 0.01:
                account = rec.account_id.with_context(show_parent_account=True).sudo()
                label = f"{account.code or ''} {account.name or ''}".strip() or _('this account')
                raise ValidationError(_(
                    'Configured percentage (%(applied).2f%%) for %(account)s '
                    'exceeds the available percentage. Remaining is only '
                    '%(remaining).2f%% (%(prior).2f%% already allocated in '
                    'approved periods).',
                    applied=rec.applied_percentage,
                    account=label,
                    remaining=max(remaining, 0.0),
                    prior=prior,
                ))

            # 2) Amount: only checked if the percentage check passed.
            if rec.allocated_budget_amount > rec.final_distributed_amount + 0.01:
                raise ValidationError(_(
                    "Allocated Budget Amount cannot be more than the "
                    "Final Distributed Amount."
                ))