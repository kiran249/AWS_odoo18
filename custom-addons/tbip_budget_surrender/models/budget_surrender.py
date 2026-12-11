import json
from lxml import etree
from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError
import logging
_logger = logging.getLogger(__name__)


class BudgetSurrender(models.Model):
    _name = 'budget.surrender'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin']
    _description = 'Budget Surrender'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        default=lambda self: _('New'),
        readonly=True,
        copy=False,
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
    ], default='draft', tracking=True)

    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        required=True,
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        required=True,
    )

    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True,
    )

    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    surrender_line_ids = fields.One2many(
        'budget.surrender.line',
        'surrender_id',
    )
    
    adjustment_id = fields.Many2one(
        'budget.distribution.t1',
        string='T1 Revision',
        readonly=True,
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'budget.surrender'
                ) or _('New')
        return super().create(vals_list)
    
    def action_fetch_budget_lines(self):
        self.ensure_one()

        self.surrender_line_ids.unlink()

        budgets = self.env['budget.budget'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
        ])

        vals_list = []

        for budget in budgets:

            lines = budget.budget_line_ids.filtered(
                lambda l: l.segment1 and l.segment1.id in
                self.env['account.analytic.account'].search([
                    ('id', 'child_of', self.segment1.id)
                ]).ids
                and l.account_id.with_context(
                    show_parent_account=True
                ).account_budget_type == 'bu_managed'
            )

            for line in lines:

                allocated_budget = line.planned_amount
                distributed_budget = line.approved_amount
                commitment =  line.encum or 0.0   
                procurement =  0.0

                vals_list.append((0, 0, {
                    'budget_line_id': line.id,

                    'segment1': line.segment1.id,
                    'segment2': line.segment2.id,
                    'segment3': line.segment3.id,
                    'segment4': line.segment4.id,
                    'segment5': line.segment5.id,
                    'segment6': line.segment6.id,
                    'segment7': line.segment7.id,
                    'segment8': line.segment8.id,
                    'segment9': line.segment9.id,
                    'segment10': line.segment10.id,

                    'account_id': line.account_id.id,

                    'distributed_budget': distributed_budget,
                    'allocated_budget': allocated_budget,

                    'outstanding_commitments': commitment,
                    'planned_procurement': procurement,
                }))

        self.write({
            'surrender_line_ids': vals_list
        })

    def action_fetch_commitments_planned_procurement(self):
        pass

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
                    "//field[@name='surrender_line_ids']//field[@name='segment1']"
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
                    if view_type == 'list':
                        node.set('column_invisible', '1')
                    else:
                        node.set('invisible', '1')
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
    
    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'approved':
            self._create_t1_revision()
    
        return res
    
    def _get_t1_signed_deltas(self):
        self.ensure_one()
        deltas = {}
    
        for line in self.surrender_line_ids:
            if not line.account_id:
                continue
    
            amount = line.revised_distributed_budget or 0.0
            
    
            if amount:
                deltas[line.account_id.id] = \
                    deltas.get(line.account_id.id, 0.0) + amount
                    
    
        return deltas
    
    
    def _create_t1_revision(self):
        T1 = self.env['budget.distribution.t1'].sudo()
        Config = self.env['revision.config'].sudo()
    
        for surrender in self: 
            deltas = surrender._get_t1_signed_deltas()
            
    
            if not deltas:
                continue
    
            t1 = T1.search([
                ('fiscal_year_id', '=', surrender.fiscal_year_id.id),
                ('segment1', '=', surrender.segment1.id),
                ('state', '=', 'approved'),
            ], order='id desc', limit=1)
    
            if not t1:
                continue
    
            config = Config._get_for_model('budget.distribution.t1')
    
            if not config:
                continue
            if not config.line_ids:
                raise ValidationError(_(
                    "Revision Configuration for Budget Distribution T1 does not "
                    "contain any One2many Data. Please configure the Line Fields To Copy "
                    "before creating a revision."
                ))

    
            action = config.create_revision(t1)
            new_rev = T1.browse(action.get('res_id')) if action else T1
            print("Revision:", new_rev.name)
            print("Lines:", len(new_rev.distribution_line_ids))
    
            if not new_rev:
                continue
    
            for t1_line in new_rev.distribution_line_ids:
                delta = deltas.get(t1_line.account_id.id)
                if delta:
                    t1_line.adjusted_amount = delta
    
            new_rev.adjustment_id = surrender.id
            
    
        return True


class BudgetSurrenderLine(models.Model):
    _name = 'budget.surrender.line'
    _description = 'Budget Surrender Line'
    _order = 'sequence,id'

    sequence = fields.Integer(default=10)

    surrender_id = fields.Many2one(
        'budget.surrender',
        required=True,
        ondelete='cascade',
    )

    company_id = fields.Many2one(
        related='surrender_id.company_id',
        store=True,
    )

    currency_id = fields.Many2one(
        related='surrender_id.currency_id',
        store=True,
    )

    segment1 = fields.Many2one('account.analytic.account')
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
        string='Account'
    )

    budget_line_id = fields.Many2one(
        'budget.line',
        string='Budget Line'
    )

    distributed_budget = fields.Monetary(
        string='Distributed Budget'
    )

    allocated_budget = fields.Monetary(
        string='Allocated Budget'
    )

    budget_balance = fields.Monetary(
        compute='_compute_amounts',
        store=True,
    )

    outstanding_commitments = fields.Monetary(
        string='Outstanding Commitments'
    )

    planned_procurement = fields.Monetary(
        string='Planned Procurement'
    )

    available_for_surrender = fields.Monetary(
        compute='_compute_amounts',
        store=True,
    )

    proposed_surrender_amount = fields.Monetary(
        string='Proposed Surrender'
    )

    acceptable_surrender_amount = fields.Monetary(
        compute='_compute_amounts',
        store=True,
    )

    revised_distributed_budget = fields.Monetary(
        compute='_compute_amounts',
        store=True,
    )

    @api.depends(
        'distributed_budget',
        'allocated_budget',
        'outstanding_commitments',
        'planned_procurement',
        'proposed_surrender_amount',
    )
    def _compute_amounts(self):
        for rec in self:

            rec.budget_balance = abs(
                rec.distributed_budget
                - rec.allocated_budget
            )

            rec.available_for_surrender = abs(
                rec.budget_balance
                - rec.outstanding_commitments
                - rec.planned_procurement
            )

            rec.acceptable_surrender_amount = abs(min(
                rec.available_for_surrender,
                rec.proposed_surrender_amount,
            ))

            rec.revised_distributed_budget = abs(
                rec.distributed_budget
                - rec.acceptable_surrender_amount
            )


    # @api.model
    # def get_views(self, views, options=None):
    #     res = super().get_views(views, options)
    #     form_meta = res['views'].get('form')
    #     if not form_meta:
    #         return res
    #     arch_str = form_meta.get('arch')
    #     if not arch_str:
    #         return res
    #     try:
    #         if isinstance(arch_str, bytes):
    #             arch = etree.fromstring(arch_str)
    #         else:
    #             arch = etree.fromstring(arch_str.encode('utf-8'))
    #     except Exception:
    #         return res

    #     company_allowed_plans = self.env.company.allowed_analytic_plan_ids
    #     user = self.env.user
    #     for node in arch.xpath("//field"):
    #         field_name = node.get('name')
    #         if not field_name or not field_name.startswith('segment'):
    #             continue
    #         plan = self.env['account.analytic.plan'].search(
    #             [('segments', '=', field_name)], limit=1,
    #         )
    #         if not plan or plan not in company_allowed_plans:
    #             node.set('column_invisible', '1')
    #             try:
    #                 modifiers = json.loads(node.get('modifiers') or '{}')
    #             except Exception:
    #                 modifiers = {}
    #             modifiers['column_invisible'] = True
    #             node.set('modifiers', json.dumps(modifiers))
    #             continue
    #         node.set('string', plan.name or field_name.capitalize())

    #         allowed_field = f'allowed_{field_name}_ids'
    #         allowed_values = getattr(
    #             user, allowed_field, self.env['account.analytic.account'],
    #         )
    #         allowed_ids = allowed_values.ids
    #         if allowed_ids:
    #             node.set(
    #                 'domain',
    #                 f"[('id','child_of',{allowed_ids}),"
    #                 f"('block_entries','=',False)]",
    #             )
    #         else:
    #             node.set(
    #                 'domain',
    #                 f"[('plan_id','=',{plan.id}),"
    #                 f"('block_entries','=',False)]",
    #             )
    #     form_meta['arch'] = etree.tostring(arch, encoding='unicode')
    #     return res