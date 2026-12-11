import json
from lxml import etree
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


class BudgetAdjustmentT1Request(models.Model):
    _name = 'budget.adjustment.t1.request'
    _description = 'Budget Adjustment T1 Request'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default='New', copy=False, readonly=True, index=True)
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year', required=True,tracking=True)
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Status', default='draft', copy=False, tracking=True)
    clearance_status = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('partial', 'Partial'),
            ('fulfilled', 'Fulfilled'),
            ('closed', 'Closed'),        
        ],
        string='Clearance Status',compute='_compute_clearance_status',store=True)
    company_id = fields.Many2one('res.company', string='Company',default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', store=True,readonly=True) 
    adjustment_request_line_ids = fields.One2many('budget.adjustment.t1.request.line', 'adjustment_request_id', string='Request Lines')
    adjustment_request_line_groups_json = fields.Char(compute='_compute_adjustment_request_line_groups_json')
    request_line_row_col_count = fields.Integer(compute='_compute_request_line_row_col_count')
    total_additional_budget_requested = fields.Monetary(
        string='Total Additional Budget Requested',
        compute='_compute_request_line_totals',
        store=True,
        currency_field='currency_id',
    )
    total_balance_granted = fields.Monetary(
        string='Total Balance on Budget Request',
        compute='_compute_request_line_totals',
        store=True,
        currency_field='currency_id',
    )
    manually_closed = fields.Boolean(
        string='Manually Closed',
        default=False,
        copy=False,
        help='Set when the user closes this request via the "Close" button, '
            'regardless of remaining balance.',
    )
    request_level = fields.Selection(
        selection=[
            ('t1', 'Tier 1'),
            ('t2', 'Tier 2'),
        ],
        string='Request Level',
        default=lambda self: self.env.context.get('default_request_level', 't1'),
        required=True,
    )

    @api.depends(
        'adjustment_request_line_ids.additional_budget_requested',
        'adjustment_request_line_ids.balance_granted',
    )
    def _compute_request_line_totals(self):
        for rec in self:
            rec.total_additional_budget_requested = sum(
                rec.adjustment_request_line_ids.mapped('additional_budget_requested')
            )
            rec.total_balance_granted = sum(
                rec.adjustment_request_line_ids.mapped('balance_granted')
            )

    @api.depends('adjustment_request_line_ids')
    def _compute_adjustment_request_line_groups_json(self):
        groups = json.dumps([
            {
                'label': 'Budget Request Granted',
                'columns': [
                    'contingency',
                    'undistributed_budget',
                    'approved_additional_budget',
                ],
            },
        ])
        for rec in self:
            rec.adjustment_request_line_groups_json = groups

    @api.depends()
    def _compute_request_line_row_col_count(self):
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        visible_segments = 0
        for i in range(1, 11):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', f'segment{i}')], limit=1
            )
            if plan and plan in company_allowed_plans:
                visible_segments += 1
        # leading columns before the grouped block:
        # segments (dynamic) + account_id + distributed_budget
        # + allocated_budget + budget_balance + additional_budget_requested
        count = visible_segments + 5
        for rec in self:
            rec.request_line_row_col_count = count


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
                    "//field[@name='adjustment_request_line_ids']"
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

                # if view_type == 'form' and node in line_segment1_nodes:
                #     # Line-level segment1: unrestricted for T1 requests (all orgs),
                #     # restricted to Tier 2 only for T2 requests.
                #     allowed_field = f'allowed_{field_name}_ids'
                #     allowed_values = getattr(
                #         user, allowed_field, self.env['account.analytic.account']
                #     )
                #     base = (
                #         f"[('id','child_of',{allowed_values.ids}),('block_entries','=',False)]"
                #         if allowed_values else
                #         f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
                #     )
                #     node.set(
                #         'domain',
                #         f"{base} + ([('tier_type_id.tier','=','2')] if request_level == 't2' else [])",
                #     )
                #     continue
                
                # Line-level segment1: scope to header segment1 + descendants.
                # Extra: still enforce tier=2 for T2 requests.
                if view_type == 'form' and node in line_segment1_nodes:
                    node.set(
                        'domain',
                        "[('id','child_of',parent.segment1),"
                        "('block_entries','=',False)]"
                        " + ([('tier_type_id.tier','=','2')] if request_level == 't2' else [])",
                    )
                    continue

                # Header segment1 (and every other segment field)
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account']
                )
                base = (
                    f"[('id','child_of',{allowed_values.ids}),('block_entries','=',False)]"
                    if allowed_values else
                    f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
                )
                if field_name == 'segment1':
                    node.set(
                        'domain',
                        f"{base} + [('tier_type_id.tier','=', '1' if request_level == 't1' else '2')]",
                    )
                else:
                    node.set('domain', base)
    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
        return res
    
    
     
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                level = vals.get('request_level') or self.env.context.get('default_request_level') or 't1'
                code = (
                    'budget.adjustment.t2.request' if level == 't2'
                    else 'budget.adjustment.t1.request'
                )
                vals['name'] = self.env['ir.sequence'].next_by_code(code) or 'New'

        return super().create(vals_list)
    
    
    def action_fetch_from_t2_requests(self):
        self.ensure_one()

        if self.request_level != 't1':
            raise ValidationError(_("This action is only available for Tier 1 requests."))
        if not self.segment1:
            raise ValidationError(_("Please select an Organization first."))

        child_org_ids = self.env['account.analytic.account'].search([
            ('id', 'child_of', self.segment1.id),
            ('id', '!=', self.segment1.id),
        ]).ids

        t2_requests = self.search([
            ('request_level', '=', 't2'),
            ('state', '=', 'approved'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1', 'in', child_org_ids),
        ])
        if not t2_requests:
            raise ValidationError(_(
                "No approved Tier 2 requests found for the child organizations of %s."
            ) % self.segment1.display_name)

        segment_fields = ['segment%d' % i for i in range(1, 11)]

        # T1 lines already copied from a T2 line
        existing = {
            l.source_t2_line_id.id: l
            for l in self.adjustment_request_line_ids
            if l.source_t2_line_id
        }

        created, updated = [], 0
        for t2_line in t2_requests.mapped('adjustment_request_line_ids'):
            requested = t2_line.additional_budget_requested or 0.0
            line = existing.get(t2_line.id)
            if line:
                if line.additional_budget_requested != requested:
                    line.additional_budget_requested = requested
                    updated += 1
                continue

            vals = {
                'adjustment_request_id': self.id,
                'source_t2_line_id': t2_line.id,
                'account_id': t2_line.account_id.id,
                'distributed_budget': t2_line.distributed_budget,
                'allocated_budget': t2_line.allocated_budget,
                'additional_budget_requested': requested,
            }
            for f in segment_fields:
                vals[f] = t2_line[f].id or False
            created.append(vals)

        if created:
            self.env['budget.adjustment.t1.request.line'].create(created)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Tier 2 requests fetched"),
                'message': _("%(c)s line(s) added, %(u)s existing line(s) updated.",
                            c=len(created), u=updated),
                'type': 'success',
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
    
    def action_load_from_allocation(self):
        self.ensure_one()

        allocation = self.env['budget.allocation'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
        ])
        if not allocation:
            raise ValidationError(_("No Budget Allocation found for the selected Fiscal Year."))

        Analytic = self.env['account.analytic.account']
        segment_fields = ['segment%d' % i for i in range(1, 11)]

        allowed_org_ids = None          # None = no organization filter
        skipped_orgs = Analytic
        if self.segment1:
            # the organization itself and everything below it
            subtree = Analytic.search([('id', 'child_of', self.segment1.id)])

            # requests already created for organizations below this one
            other_requests = self.search([
                ('id', '!=', self.id),
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('segment1', 'in', (subtree - self.segment1).ids),
            ])
            covered = Analytic
            if other_requests:
                # a request covers its organization and everything below it
                covered = Analytic.search([
                    ('id', 'child_of', other_requests.mapped('segment1').ids),
                ])
            allowed_org_ids = set((subtree - covered).ids)
            skipped_orgs = other_requests.mapped('segment1')

        self.adjustment_request_line_ids.unlink()

        vals_list = []
        for line in allocation.allocated_line_ids:
            if allowed_org_ids is not None and line.segment1.id not in allowed_org_ids:
                continue
            vals = {
                'adjustment_request_id': self.id,
                'account_id': line.account_id.id,
                'distributed_budget': line.final_distributed_amount,
                'allocated_budget': line.allocated_budget_amount,
            }
            for f in segment_fields:
                vals[f] = line[f].id or False
            vals_list.append(vals)

        if vals_list:
            self.env['budget.adjustment.t1.request.line'].create(vals_list)

        message = _("%s line(s) loaded.") % len(vals_list)
        if skipped_orgs:
            message += _(" Skipped, already have a request: %s.") % ", ".join(
                skipped_orgs.mapped('display_name'))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Load"),
                'message': message,
                'type': 'info',
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
            
            
    
    # @api.depends('state')
    # def _compute_clearance_status(self):
    #     for rec in self:
    #         if rec.state == 'approved':
    #             rec.clearance_status = 'open'
    #         else:
    #             rec.clearance_status = False
    
    @api.depends(
        'state',
        'manually_closed',
        'adjustment_request_line_ids.additional_budget_requested',
        'adjustment_request_line_ids.contingency',
        'adjustment_request_line_ids.undistributed_budget',
        'adjustment_request_line_ids.approved_additional_budget',
    )
    def _compute_clearance_status(self):
        for rec in self:

            if rec.manually_closed:
                rec.clearance_status = 'closed'
                continue

            request_lines = rec.adjustment_request_line_ids.filtered(
                lambda l: (l.additional_budget_requested or 0.0) > 0
            )

            if not request_lines:
                rec.clearance_status = False
                continue

            rounding = rec.currency_id.rounding or 0.01

            any_fully_granted = False
            all_fully_granted = True

            for line in request_lines:
                req = line.additional_budget_requested or 0.0
                granted = (
                    (line.contingency or 0.0)
                    + (line.undistributed_budget or 0.0)
                    - (line.approved_additional_budget or 0.0)
                )

                if float_compare(granted, req, precision_rounding=rounding) >= 0:
                    any_fully_granted = True
                else:
                    all_fully_granted = False

            if all_fully_granted:
                rec.clearance_status = 'fulfilled' 
            elif any_fully_granted:
                rec.clearance_status = 'partial'
            else:
                rec.clearance_status = 'open'
    
    def action_close_clearance(self):
        for rec in self:
            rec.manually_closed = True
        

class BudgetAdjustmentT1RequestLine(models.Model):
    _name = 'budget.adjustment.t1.request.line'
    _description = 'Budget Adjustment T1 Request Line'

    adjustment_request_id = fields.Many2one('budget.adjustment.t1.request', string='Adjustment', required=True,ondelete='cascade', index=True)
    currency_id = fields.Many2one('res.currency', related='adjustment_request_id.currency_id', store=True,readonly=True)

    
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')

    budget_ceiling_type_id = fields.Many2one('budget.ceiling.type', string='Ceiling Type')
    account_id = fields.Many2one('account.account', string='Account',context={'show_parent_account': True})

    distributed_budget = fields.Monetary(string='Distributed Budget', currency_field='currency_id')
    allocated_budget = fields.Monetary(string='Allocated Budget', currency_field='currency_id')
    budget_balance = fields.Monetary(string='Budget Balance', compute='_compute_budget_balance',store=True, currency_field='currency_id')
    additional_budget_requested = fields.Monetary(string='Additional Budget Requested', currency_field='currency_id')
    contingency = fields.Monetary(string='Contingency', currency_field='currency_id')
    undistributed_budget = fields.Monetary(string='Undistributed Budget', currency_field='currency_id')
    approved_additional_budget = fields.Monetary(string='Approved Additional Budget', currency_field='currency_id')
    amount_granted = fields.Monetary(string='Granted', currency_field='currency_id', compute='_compute_amount_granted', store=True)
    revised_distributed_budget=fields.Monetary(string='Revised Distributed Budget ',compute="_compute_revised_distributed_budget", currency_field='currency_id',store=True)
    balance_granted = fields.Monetary(string="Balance on Budget Request",compute="_compute_balance_granted",currency_field="currency_id",store=True)
    
    
    request_level = fields.Selection(
        related='adjustment_request_id.request_level',
        string='Request Level',
        store=False,
    )
    #reverse o2m added only for get granted value from budget adjustment t1 line
    adjustment_line_ids = fields.One2many('budget.adjustment.t1.line','budget_adjustment_t1_request_line_id',string='Adjustment Lines')
    source_t2_line_id = fields.Many2one(
        'budget.adjustment.t1.request.line',
        string='Source T2 Line',
        copy=False,
        ondelete='set null',
        index=True,
    )   

    @api.depends('distributed_budget', 'allocated_budget')
    def _compute_budget_balance(self):
        for line in self:
            line.budget_balance = (line.distributed_budget or 0.0) \
                - (line.allocated_budget or 0.0)
                
    
    @api.depends('distributed_budget', 'contingency', 'undistributed_budget', 'approved_additional_budget')
    def _compute_revised_distributed_budget(self):
        for rec in self:
            rec.revised_distributed_budget = (
                (rec.distributed_budget or 0.0)
                + (
                    (rec.contingency or 0.0)
                    + (rec.undistributed_budget or 0.0)
                    - (rec.approved_additional_budget or 0.0)
                )
            )
            
    @api.depends('additional_budget_requested', 'contingency', 'undistributed_budget', 'approved_additional_budget')
    def _compute_balance_granted(self):
        for rec in self:
            rec.balance_granted = (
                (rec.additional_budget_requested or 0.0)
                - (rec.contingency or 0.0)
                - (rec.undistributed_budget or 0.0)
                - (rec.approved_additional_budget or 0.0)
            )
            
    
    
    @api.depends('contingency', 'undistributed_budget', 'approved_additional_budget')
    def _compute_amount_granted(self):
        for rec in self:
            rec.amount_granted = (
                (rec.contingency or 0.0)
                + (rec.undistributed_budget or 0.0)
                + (rec.approved_additional_budget or 0.0)
            )
                
    
    
    
                
                
    