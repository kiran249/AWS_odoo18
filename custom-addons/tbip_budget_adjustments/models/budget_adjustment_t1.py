import json

from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


class BudgetAdjustmentT1(models.Model):
    _name = 'budget.adjustment.t1'
    _description = 'Budget Adjustment T1'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Reference', default='New', copy=False, readonly=True, index=True)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string='Fiscal Year', required=True,
        tracking=True)
    to_t1 = fields.Many2many(
        'account.analytic.account',
        relation='budget_adjustment_t1_to_rel',
        column1='adjustment_id', column2='analytic_id',
        string='Tier1(To)', domain=[('tier_type_id.tier', '=', 1)])
    from_t1 = fields.Many2many(
        'account.analytic.account',
        relation='budget_adjustment_t1_from_rel',
        column1='adjustment_id', column2='analytic_id',
        string='T1(From)', domain=[('tier_type_id.tier', '=', 1)])
    to_line_ids = fields.One2many(
        'budget.adjustment.t1.line', 'adjustment_id', string='To Lines',
        domain=[('line_type', '=', 'to')],
        context={'default_line_type': 'to'})
    from_line_ids = fields.One2many(
        'budget.adjustment.t1.line', 'adjustment_id', string='From Lines',
        domain=[('line_type', '=', 'from')],
        context={'default_line_type': 'from'})
    total_receiving = fields.Monetary(
        string='Total Receiving', compute='_compute_totals', store=True,
        currency_field='currency_id')
    total_giving = fields.Monetary(
        string='Total Giving', compute='_compute_totals', store=True,
        currency_field='currency_id')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
           
        ],
        string='Status', default='draft', copy=False, tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', store=True,
        readonly=True)
    
    allowed_from_account_ids = fields.Many2many('account.account')
    available_to_t1_ids = fields.Many2many('account.analytic.account',compute="_compute_available_to_t1_ids")
    show_request = fields.Boolean(compute="_compute_show_request",store=False)
    total_additional_budget_requested = fields.Monetary(
        string='Total Additional Budget Requested',
        compute='_compute_to_line_totals',
        store=True,
        currency_field='currency_id',
    )
    total_balance_on_budget_request = fields.Monetary(
        string='Total Balance on Budget Request',
        compute='_compute_to_line_totals',
        store=True,
        currency_field='currency_id',
    )
    total_amount_granted = fields.Monetary(
        string='Total Amount Granted',
        compute='_compute_to_line_totals',
        store=True,
        currency_field='currency_id',
    )

    @api.depends(
        'to_line_ids.additional_budget_requested',
        'to_line_ids.balance_on_budget_request',
        'to_line_ids.amount_granted',
    )
    def _compute_to_line_totals(self):
        for rec in self:
            rec.total_additional_budget_requested = sum(
                rec.to_line_ids.mapped('additional_budget_requested')
            )
            rec.total_balance_on_budget_request = sum(
                rec.to_line_ids.mapped('balance_on_budget_request')
            )
            rec.total_amount_granted = sum(
                rec.to_line_ids.mapped('amount_granted')
            )


    @api.depends("to_line_ids.budget_adjustment_t1_request_id")  
    def _compute_show_request(self):
        for rec in self:
            rec.show_request = any(
                rec.to_line_ids.mapped("budget_adjustment_t1_request_id")
            )
            
    
    
    @api.depends('fiscal_year_id')
    def _compute_available_to_t1_ids(self):
        Request = self.env['budget.adjustment.t1.request']
    
        for rec in self:
            requests = Request.search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('state', 'in', ['pending_approval', 'approved']),
                ('clearance_status', 'in', ['open','partial']),('request_level', '=', 't1')
            ])
    
            rec.available_to_t1_ids = requests.mapped('segment1')

    # @api.depends('to_line_ids.account_id')
    # def _compute_allowed_from_account_ids(self):
    #     for rec in self:
    #         rec.allowed_from_account_ids = rec.to_line_ids.mapped(
    #             'account_id.adjustment_from_ids'
    #         )
    
    
    # @api.constrains('to_t1', 'from_t1')
    # def _check_to_from_overlap(self):
    #     for rec in self:
    #         common = rec.to_t1 & rec.from_t1
    #         if common:
    #             raise ValidationError(_(
    #                 "The following T1(s) are selected in both 'Tier1(To)' and "
    #                 "'Tier1(From)':\n%s"
    #             ) % ", ".join(common.mapped('display_name')))
                
                
    def action_load_to_lines(self):
        self.ensure_one()  
        self.to_line_ids.unlink() 
        Request = self.env['budget.adjustment.t1.request']
    
        # Selected T1 + all child T1s
        segment_ids = []
        if self.to_t1:
            segment_ids = self.env['account.analytic.account'].search([
                ('id', 'child_of', self.to_t1.ids)
            ]).ids
    
        requests = Request.search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state', '=', 'approved'),('request_level', '=', 't1')
        ])
    
        vals_list = []
    
        for request in requests:
            for line in request.adjustment_request_line_ids:

                if segment_ids and line.segment1.id not in segment_ids:
                    continue

                if not (line.additional_budget_requested or 0.0) > 0:
                    continue

                vals_list.append({
                    'adjustment_id': self.id,
                    'budget_adjustment_t1_request_id': request.id,
                    'budget_adjustment_t1_request_line_id': line.id,
                    'line_type': 'to',
                    'segment1': line.segment1.id,
                    'segment2': line.segment2.id if line.segment2 else False,
                    'segment3': line.segment3.id if line.segment3 else False,
                    'segment4': line.segment4.id if line.segment4 else False,
                    'segment5': line.segment5.id if line.segment5 else False,
                    'segment6': line.segment6.id if line.segment6 else False,
                    'segment7': line.segment7.id if line.segment7 else False,
                    'segment8': line.segment8.id if line.segment8 else False,
                    'segment9': line.segment9.id if line.segment9 else False,
                    'segment10': line.segment10.id if line.segment10 else False,
                    'balance_on_budget_request':line.balance_granted,
                    'account_id': line.account_id.id,
                    'distributed_budget': line.distributed_budget,
                    'allocated_budget': line.allocated_budget,
                    'additional_budget_requested': line.additional_budget_requested,
                })
    
        if vals_list:
            self.env['budget.adjustment.t1.line'].create(vals_list)
            
    def action_load_from_lines(self):
        self.ensure_one()
    
        self.from_line_ids.unlink()
    
        vals_list = []
        for analytic in self.from_t1:
            vals_list.append({
                'adjustment_id': self.id,
                'line_type': 'from',
                'segment1': analytic.id,
            })
    
        if vals_list:
            self.env['budget.adjustment.t1.line'].create(vals_list)
    
    
                
                

    @api.depends('to_line_ids.additional_budget_requested',
                 'from_line_ids.additional_budget_requested')
    def _compute_totals(self):
        for rec in self:
            rec.total_receiving = sum(
                rec.to_line_ids.mapped('additional_budget_requested'))
            rec.total_giving = sum(
                rec.from_line_ids.mapped('additional_budget_requested'))

    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('name', 'New') == 'New':
    #             vals['name'] = self.env['ir.sequence'].next_by_code(
    #                 'budget.adjustment.t1') or 'New'
    #     return super().create(vals_list)
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'budget.adjustment.t1'
                ) or 'New'
    
        records = super().create(vals_list)
        records._update_budget_amounts()
       
        return records
    
    def write(self, vals):
        newly_approving = self.env['budget.adjustment.t1']
        if vals.get('state') == 'approved':
            newly_approving = self.filtered(lambda r: r.state != 'approved')

        res = super().write(vals)
        self._update_budget_amounts()

        if newly_approving:
            newly_approving._apply_granted_to_request_lines()
            newly_approving._create_t1_revision()

        return res

    def _apply_granted_to_request_lines(self):
        """On approval, push the manually entered granted amounts from the
        To-lines onto their linked request lines.
        contingency            -> request line contingency
        surrendered_budget     -> request line undistributed_budget
        approved_additional_financing -> request line approved_additional_budget
        Values are accumulated so multiple approved adjustments add up.
        """
        for rec in self:
            for line in rec.to_line_ids:
                request_line = line.budget_adjustment_t1_request_line_id
                if not request_line:
                    continue
                request_line.write({
                    'contingency': (request_line.contingency or 0.0)
                    + (line.contingency or 0.0),
                    'undistributed_budget': (
                        request_line.undistributed_budget or 0.0
                    ) + (line.surrendered_budget or 0.0),
                    'approved_additional_budget': (
                        request_line.approved_additional_budget or 0.0
                    ) + (line.approved_additional_financing or 0.0),
                })

    def _get_t1_signed_deltas_by_tier1(self):
        """Return {tier1_id: {account_id: signed_amount}} for this adjustment,
        built from TO lines only.

        The T1 distribution exists at the Tier-1 organisation level (the
        Tier1(To) orgs on the header), keyed by account. The TO lines carry
        sub-organisations (children of the Tier-1 orgs), so each line's
        amount granted is rolled up to the Tier-1 ancestor it belongs to,
        aggregated per account.
        """
        self.ensure_one()
        tier1_orgs = self.to_t1
        deltas = {}
        for line in self.to_line_ids:
            if not line.segment1 or not line.account_id:
                continue
            # Find the Tier-1 ancestor of this line's organisation by walking
            # up the parent chain until we reach one of the Tier1(To) orgs.
            node = line.segment1
            tier1 = self.env['account.analytic.account']
            while node:
                if node in tier1_orgs:
                    tier1 = node
                    break
                node = node.parent_id
            if not tier1:
                continue
            seg_map = deltas.setdefault(tier1.id, {})
            # seg_map[line.account_id.id] = seg_map.get(line.account_id.id, 0.0) \
            #     + (line.amount_granted or 0.0)
            account = line.with_context(show_parent_account=True).sudo().account_id
            key = (line.segment1.id, account.id)
            seg_map[key] = seg_map.get(key, 0.0) + (line.amount_granted or 0.0)

            #seg_map[account.id] = seg_map.get(account.id, 0.0) + (
             #   line.amount_granted or 0.0
            #)
        return deltas

    def _create_t1_revision(self):
        """For each approved T1 adjustment, create one revised T1 distribution
        per Tier-1 organisation (Tier1(To)) present on the TO lines. For each
        organisation: find the matching approved distribution (same fiscal year
        + Tier-1 segment1), create a revision through the revision framework,
        post the per-account amount granted onto the matching revision lines,
        and link the new revision back to this adjustment."""
        T1 = self.env['budget.distribution.t1'].sudo()
        Config = self.env['revision.config'].sudo()
        config = Config._get_for_model('budget.distribution.t1')
        if not config:
            return True

        for adj in self:
            deltas_by_tier1 = adj._get_t1_signed_deltas_by_tier1()
            if not deltas_by_tier1:
                continue

            for tier1_id, deltas in deltas_by_tier1.items():
                if not any(deltas.values()):
                    continue

                t1 = T1.search([
                    ('fiscal_year_id', '=', adj.fiscal_year_id.id),
                    ('segment1', '=', tier1_id),
                    ('state', '=', 'approved'),
                ], order='id desc', limit=1)
                if not t1:
                    org = self.env['account.analytic.account'].browse(tier1_id)
                    raise ValidationError(_(
                        "No approved T1 Distribution found for "
                        "Fiscal Year '%(fy)s' and Organisation '%(org)s'. "
                        "Cannot create the revision.",
                        fy=adj.fiscal_year_id.display_name or '',
                        org=org.display_name or tier1_id,
                    ))

                # create_revision archives t1 and returns an act_window on the
                # new (active, draft) revision; grab it to post the adjustments.
                action = config.create_revision(t1)
                new_rev = T1.browse(action.get('res_id')) if action else T1
                if not new_rev:
                    continue

                for t1_line in new_rev.distribution_line_ids:
                    t1_line.old_adjustment_amount = (
                    (t1_line.old_adjustment_amount or 0.0)
                    + (t1_line.adjusted_amount or 0.0)
                    )
                    t1_line.adjusted_amount = 0.0
                    # Apply only this adjustment's delta to its matching account lines.
                    account_id = t1_line.with_context(show_parent_account=True).sudo().account_id.id
                    key = (t1_line.segment1.id, account_id)

                    delta = deltas.get(key)
                    if delta:
                        t1_line.adjusted_amount = delta

                new_rev.write({
                    'adjustment_t1_id': adj.id,
                    'adjustment_id': False,
                })
        return True

    def _update_budget_amounts(self):
        AllocatedLine = self.env['allocated.line']
    
        for rec in self:
            if not rec.fiscal_year_id:
                continue
    
            lines = rec.to_line_ids | rec.from_line_ids
            if not lines:
                continue
    
           
    
            for line in lines:
                account = line.with_context(show_parent_account=True).sudo().account_id

                
                alloc_lines = AllocatedLine.search([
                    ('allocation_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                    ('segment1', '=', line.segment1.id),
                    ('account_id', '=', account.id),
                ])
    
                line.distributed_budget = sum(
                    alloc_lines.mapped('final_distributed_amount')
                )
                line.allocated_budget = sum(
                    alloc_lines.mapped('allocated_budget_amount')
                )
                
    
    
    
    # ------------------------------------------------------------------
    #  Workflow (simple state only - no tier validation for now)
    # ------------------------------------------------------------------
    # def action_confirm(self):
    #     for rec in self:
    #         rec._check_totals_match()
    #         rec.state = 'confirmed'
    #
    # def action_approve(self):
    #     for rec in self:
    #         rec._check_totals_match()
    #         rec.state = 'approved'

    # def action_reject(self):
    #     self.write({'state': 'rejected'})
    #
    # def action_reset_to_draft(self):
    #     self.write({'state': 'draft'})

    # def _check_totals_match(self):
    #     for rec in self:
    #         rounding = rec.currency_id.rounding or 0.01
    #         if float_compare(rec.total_receiving, rec.total_giving,
    #                          precision_rounding=rounding) != 0:
    #             raise ValidationError(_(
    #                 "Total Receiving (%(r)s) must equal Total Giving "
    #                 "(%(g)s).",
    #                 r=rec.total_receiving, g=rec.total_giving,
    #             ))

    # ------------------------------------------------------------------
    #  Segment columns: relabel by analytic plan, hide non-allowed plans,
    #  apply per-user allowed domain. Mirrors the budget.adjustment pattern,
    #  adapted to the to_line_ids / from_line_ids lists.
    # ------------------------------------------------------------------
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

            to_line_segment1_nodes = set()
            from_line_segment1_nodes = set()
            if view_type == 'form':
                to_line_segment1_nodes = set(arch.xpath(
                    "//field[@name='to_line_ids']//field[@name='segment1']"
                ))
                from_line_segment1_nodes = set(arch.xpath(
                    "//field[@name='from_line_ids']//field[@name='segment1']"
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

                # Line-level segment1: scope to header Tier1(To) / T1(From) + descendants
                if view_type == 'form' and node in to_line_segment1_nodes:
                    node.set('domain', "[('id', 'child_of', parent.to_t1)]")
                    continue
                if view_type == 'form' and node in from_line_segment1_nodes:
                    node.set('domain', "[('id', 'child_of', parent.from_t1)]")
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


class BudgetAdjustmentT1Line(models.Model):
    _name = 'budget.adjustment.t1.line'
    _description = 'Budget Adjustment T1 Line'

    adjustment_id = fields.Many2one(
        'budget.adjustment.t1', string='Adjustment', required=True,
        ondelete='cascade', index=True)
    line_type = fields.Selection(
        [('to', 'To'), ('from', 'From')], string='Type', required=True,
        default='to')
    currency_id = fields.Many2one(
        'res.currency', related='adjustment_id.currency_id', store=True,
        readonly=True)

    # --- Organisation / economic segments ---
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one(
        'account.analytic.account', string='Segment 10')

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type', string='Ceiling Type')
    account_id = fields.Many2one('account.account', string='Account',context={'show_parent_account': True})

    distributed_budget = fields.Monetary(
        string='Distributed Budget', currency_field='currency_id')
    allocated_budget = fields.Monetary(
        string='Allocated Budget', currency_field='currency_id')
    budget_balance = fields.Monetary(
        string='Budget Balance', compute='_compute_budget_balance',
        store=True, currency_field='currency_id')
    additional_budget_requested = fields.Monetary(
        string='Additional Budget Requested', currency_field='currency_id')

    # --- From-tab only ---
    surrendered_budget = fields.Monetary(
        string='Undistributed Budget', currency_field='currency_id')
    contingency = fields.Monetary(
        string='Contingency', currency_field='currency_id')
    approved_additional_financing = fields.Monetary(
        string='Approved Additional Financing', currency_field='currency_id')
    amount_granted = fields.Monetary(
        string='Amount Granted', currency_field='currency_id',
        compute='_compute_amount_granted', store=True)

    @api.depends('additional_budget_requested', 'surrendered_budget',
                 'contingency', 'approved_additional_financing')
    def _compute_amount_granted(self):
        for line in self:
            granted = (
                (line.surrendered_budget or 0.0)
                + (line.contingency or 0.0)
                + (line.approved_additional_financing or 0.0)
            )
            requested = line.additional_budget_requested or 0.0
            line.amount_granted = min(granted, requested)
    
    budget_adjustment_t1_request_line_id = fields.Many2one('budget.adjustment.t1.request.line',string='Request Line')    
    budget_adjustment_t1_request_id=fields.Many2one('budget.adjustment.t1.request',string="Request")
    request_status=fields.Selection(related="budget_adjustment_t1_request_id.state",string="Request Status")
    balance_on_budget_request =  fields.Monetary(string='Balance on Budget Request',currency_field='currency_id')

    @api.depends('distributed_budget', 'allocated_budget')
    def _compute_budget_balance(self):
        for line in self:
            line.budget_balance = (line.distributed_budget or 0.0) \
                - (line.allocated_budget or 0.0)
                
    
    
    
    # @api.onchange('account_id')
    # def _onchange_from_account(self):
    #     for line in self:
    #         if line.line_type != 'from':
    #             continue
    #
    #         parent = line.adjustment_id
    #         if not parent:
    #             continue
    #
    #         line.additional_budget_requested = sum(
    #             parent.to_line_ids.filtered(
    #                 lambda t:
    #                     t.account_id
    #                     and line.account_id
    #                     and line.account_id in t.account_id.adjustment_from_ids
    #             ).mapped('additional_budget_requested')
    #         )
                
                
                
    