import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ConsolidatedBudgetAllocation(models.Model):
    _name = 'consolidated.budget.allocation'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Consolidated Budget Allocation'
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
    periodicity = fields.Selection(
        selection=[
            ('annually', 'Annually'),
            ('semi_annually', 'Semi-Annually'),
            ('quarterly', 'Quarterly'),
            ('monthly', 'Monthly'),
        ],
        string='Periodicity',
    )
    half_selection = fields.Selection(
        [('h1', '1st Half'), ('h2', '2nd Half')],
        string='Half Year',
    )
    quarter_selection = fields.Selection(
        [('q1', 'Quarter 1'), ('q2', 'Quarter 2'),
         ('q3', 'Quarter 3'), ('q4', 'Quarter 4')],
        string='Quarter',
    )
    month_selection = fields.Selection(
        [(str(i), f'Month {i}') for i in range(1, 13)],
        string='Month',
    )
    allocation_method = fields.Selection(
        selection=[
            ('uniform', 'Uniform'),
            ('percentage', 'Percentage'),
            ('manual', 'Manual'),
        ],
        string='Allocation Method',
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
    consolidated_line_ids = fields.One2many(
        'consolidated.budget.allocation.line',
        'consolidated_id',
        string='Consolidated Lines',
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

    segment1 = fields.Many2one('account.analytic.account')




    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code(
                    'consolidated.budget.allocation'
                )
                vals['name'] = seq or _('New')
        return super().create(vals_list)

    def action_fetch_consolidated_data(self):
        self.ensure_one()

        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('allocation_type', '=', 'bu_managed'),
        ]

        if self.periodicity:
            domain.append(('periodicity', '=', self.periodicity))

        if self.allocation_method:
            domain.append(('allocation_method', '=', self.allocation_method))

        if self.periodicity == 'semi_annually' and self.half_selection:
            domain.append(('half_selection', '=', self.half_selection))
        elif self.periodicity == 'quarterly' and self.quarter_selection:
            domain.append(('quarter_selection', '=', self.quarter_selection))
        elif self.periodicity == 'monthly' and self.month_selection:
            domain.append(('month_selection', '=', self.month_selection))

        if self.segment1:
            domain.append(('segment1', 'child_of', self.segment1.id))

        allocations = self.env['budget.allocation'].search(domain)

        if not allocations:
            raise ValidationError(_(
                'No matching Budget Allocation record(s) found for the '
                'given Fiscal Year / Periodicity / other criteria.'
            ))

        non_approved = allocations.filtered(lambda a: a.state != 'approved')
        if non_approved:
            raise ValidationError(_(
                'The following Budget Allocation record(s) under organization "%s" '
                'are not in Approved state:\n- %s'
            ) % (
                self.segment1.display_name,
                '\n- '.join(non_approved.mapped('name')),
            ))

        self.consolidated_line_ids.unlink()

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        vals_list = []

        for allocation in allocations:
            for line in allocation.allocated_line_ids:
                vals = {
                    'consolidated_id': self.id,
                    'source_allocation_id': allocation.id,
                    'distribution_line_id': line.distribution_line_id.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'account_budget_type': line.account_budget_type,
                    'account_allocation_method': line.account_allocation_method,
                    'account_periodicity': line.account_periodicity,
                    'final_distributed_amount': line.final_distributed_amount,
                    'already_allocated_amount': line.already_allocated_amount,
                    'actual_spent_amount': line.actual_spent_amount,
                    'unallocated_budget_amount': line.unallocated_budget_amount,
                    'allocated_budget_amount': line.allocated_budget_amount,
                    'start_period': line.start_period,
                    'end_period': line.end_period,
                }
                for fname in segment_fields:
                    vals[fname] = line[fname].id if line[fname] else False
                vals_list.append(vals)

        if vals_list:
            self.env['consolidated.budget.allocation.line'].create(vals_list)
    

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
                line_segment1_nodes = set(arch.xpath(
                    "//field[@name='distribution_line_ids']"
                    "//field[@name='segment1']"
                ))
    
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
                    continue

                if view_type == 'form' and field_name == 'segment1':
                    node.set('domain', "[('tier_type_id.tier', '=', 1)]")
                    continue
    
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account']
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

class ConsolidatedBudgetAllocationLine(models.Model):
    _name = 'consolidated.budget.allocation.line'
    _description = 'Consolidated Budget Allocation Line'

    consolidated_id = fields.Many2one(
        'consolidated.budget.allocation',
        required=True,
        ondelete='cascade',
    )
    source_allocation_id = fields.Many2one(
        'budget.allocation',
        string='Source Allocation',
        readonly=True,
        help='The Budget Allocation record this line was fetched from.',
    )
    distribution_line_id = fields.Many2one(
        'budget.distribution.t1.line',
        string='Distribution Line',
    )
    company_id = fields.Many2one(
        related='consolidated_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='consolidated_id.currency_id',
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

    account_chapter_id = fields.Many2one(
        comodel_name='account.chapter',
        string='Group',
        compute='_compute_account_groups',
        store=False,
    )
    account_sub_chapter_id = fields.Many2one(
        comodel_name='account.chapter',
        string='Sub Group',
        compute='_compute_account_groups',
        store=False,
    )

    @api.depends('account_id')
    def _compute_account_groups(self):
        for rec in self:
            account = rec.account_id.with_context(show_parent_account=True)
            rec.account_chapter_id = account.chapter_group_id
            rec.account_sub_chapter_id = account.account_chapter_id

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
    )
    account_periodicity = fields.Selection([
        ('annually', 'Annually'),
        ('semi_annually', 'Semi-Annually'),
        ('quarterly', 'Quarterly'),
        ('monthly', 'Monthly'),
    ])

    final_distributed_amount = fields.Monetary(currency_field='currency_id')
    already_allocated_amount = fields.Monetary(currency_field='currency_id')
    actual_spent_amount = fields.Monetary(currency_field='currency_id')
    unallocated_budget_amount = fields.Monetary(currency_field='currency_id')
    allocated_budget_amount = fields.Monetary(currency_field='currency_id')

    start_period = fields.Date(string='Start Period')
    end_period = fields.Date(string='End Period')