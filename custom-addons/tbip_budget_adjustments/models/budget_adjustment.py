import json

from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


class BudgetAdjustment(models.Model):
    _name = 'budget.adjustment'
    _description = 'Budget Adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: 'New',
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Segment 1',
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='Status',
        default='draft',
        copy=False,
        tracking=True,
    )
    budget_adjustment_category = fields.Selection(
        selection=[
            ('between_lines', 'Between Lines'),
            ('between_chapters', 'Between Chapter'),
        ],
        string='Budget Adjustment Category',
        readonly=True,
        copy=False,
        help='Set automatically from the menu/action used to create the '
             'record (Line vs Chapter). Drives which validations apply.',
    )

    receiving_line_ids = fields.One2many(
        'budget.adjustment.line',
        'adjustment_id',
        string='Receiving Items',
        domain=[('adjustment_type', '=', 'receiving')],
        context={'default_adjustment_type': 'receiving'},
    )
    giving_line_ids = fields.One2many(
        'budget.adjustment.line',
        'adjustment_id',
        string='Giving Items',
        domain=[('adjustment_type', '=', 'giving')],
        context={'default_adjustment_type': 'giving'},
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )

    total_required = fields.Monetary(
        string='Total Receiving',
        compute='_compute_totals',
        store=True,
        currency_field='currency_id',
    )
    total_granted = fields.Monetary(
        string='Total Giving',
        compute='_compute_totals',
        store=True,
        currency_field='currency_id',
    )
    balance = fields.Monetary(
        string='Balance on Request',
        compute='_compute_totals',
        store=True,
        currency_field='currency_id',
    )
    
    clearance_status = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('partial', 'Partial'),
            ('closed', 'Closed'),        
            ('fulfilled', 'Fulfilled'),        
        ],
        string='Clearance Status',compute="_compute_clearance_status",store=True)
    
    
    total_requested = fields.Monetary(
        string='Total Requested',
        compute='_compute_totals',
        store=True,
        currency_field='currency_id',
    )

    is_closed = fields.Boolean(string='Closed', default=False, copy=False)
 
    @api.depends('total_requested', 'balance','state','is_closed')
    def _compute_clearance_status(self):
        for rec in self:
            if rec.is_closed:
                rec.clearance_status = 'closed'
                continue
            if rec.balance == rec.total_requested:
                rec.clearance_status = 'open'
            elif rec.balance > 0:
                rec.clearance_status = 'partial'
            elif rec.state == 'approved' and rec.balance == 0:
                rec.clearance_status = 'fulfilled'
 
    def action_close_clearance(self):
        self.ensure_one()
        self.is_closed = True
 

    @api.depends(
    'receiving_line_ids.additional_budget_requested',
    'receiving_line_ids.additional_budget_granted',
    'giving_line_ids.amount_granted',
    )
    def _compute_totals(self):
        for rec in self:
            rec.total_requested = sum(
                rec.receiving_line_ids.mapped('additional_budget_requested')
            )
    
            rec.total_required = sum(
                rec.receiving_line_ids.mapped('additional_budget_granted')
            )
    
            rec.total_granted = sum(
                rec.giving_line_ids.mapped('amount_granted')
            )
    
            rec.balance = rec.total_requested - rec.total_granted
            
    
   

    # Mirrors budget.distribution.t1.get_views: dynamically filters the segment
    # columns in the embedded receiving/giving line lists based on the
    # company's allowed analytic plans, relabels them with the plan name, and
    # sets a per-user allowed-domain on each visible segment field. Segment 1
    # nodes inside the line lists keep any parent-based domain declared in the
    # view; only the header Segment 1 gets the Tier 1 restriction.
    # @api.model
    # def get_views(self, views, options=None):
    #     res = super().get_views(views, options)
    
    #     for view_type in ('form', 'list'):
    #         view_meta = res['views'].get(view_type)
    #         if not view_meta:
    #             continue
    
    #         arch_str = view_meta.get('arch')
    #         if not arch_str:
    #             continue
    
    #         try:
    #             if isinstance(arch_str, bytes):
    #                 arch = etree.fromstring(arch_str)
    #             else:
    #                 arch = etree.fromstring(arch_str.encode('utf-8'))
    #         except Exception:
    #             continue
    
    #         line_segment1_nodes = set()
    #         if view_type == 'form':
    #             line_segment1_nodes = (
    #                 set(arch.xpath(
    #                     "//field[@name='receiving_line_ids']//field[@name='segment1']"
    #                 ))
    #                 |
    #                 set(arch.xpath(
    #                     "//field[@name='giving_line_ids']//field[@name='segment1']"
    #                 ))
    #             )
    
    #         company_allowed_plans = self.env.company.allowed_analytic_plan_ids
    #         user = self.env.user
    
    #         for node in arch.xpath("//field"):
    #             field_name = node.get('name')
    #             if not field_name or not field_name.startswith('segment'):
    #                 continue
    
    #             plan = self.env['account.analytic.plan'].search(
    #                 [('segments', '=', field_name)], limit=1,
    #             )
    
    #             if not plan or plan not in company_allowed_plans:
    #                 node.set('column_invisible', '1')
    #                 try:
    #                     modifiers = json.loads(node.get('modifiers') or '{}')
    #                 except Exception:
    #                     modifiers = {}
    #                 modifiers['column_invisible'] = True
    #                 node.set('modifiers', json.dumps(modifiers))
    #                 continue
    
    #             node.set('string', plan.name or field_name.capitalize())
    
                
    #             if view_type == 'form' and node in line_segment1_nodes:
    #                 continue
    
    #             tier_clause = ""
    #             if field_name == 'segment1':
    #                 tier_clause = ",('tier_type_id.tier','=',1)"
    
    #             allowed_field = f'allowed_{field_name}_ids'
    #             allowed_values = getattr(
    #                 user, allowed_field,
    #                 self.env['account.analytic.account'],
    #             )
    
    #             if allowed_values:
    #                 node.set(
    #                     'domain',
    #                     f"[('id','child_of',{allowed_values.ids}),"
    #                     f"('block_entries','=',False){tier_clause}]",
    #                 )
    #             else:
    #                 node.set(
    #                     'domain',
    #                     f"[('plan_id','=',{plan.id}),"
    #                     f"('block_entries','=',False){tier_clause}]",
    #                 )
    
    #         view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
    #     return res
    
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
                        "//field[@name='receiving_line_ids']//field[@name='segment1']"
                    ))
                    |
                    set(arch.xpath(
                        "//field[@name='giving_line_ids']//field[@name='segment1']"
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
                    continue

                # tier_clause = ""
                # if field_name == 'segment1':
                #     tier_clause = ",('tier_type_id.tier','=',1)"
                #
                # allowed_field = f'allowed_{field_name}_ids'
                # allowed_values = getattr(
                #     user, allowed_field,
                #     self.env['account.analytic.account'],
                # )
                #
                # if allowed_values:
                #     node.set(
                #         'domain',
                #         f"[('id','child_of',{allowed_values.ids}),"
                #         f"('block_entries','=',False){tier_clause}]",
                #     )
                # else:
                #     node.set(
                #         'domain',
                #         f"[('plan_id','=',{plan.id}),"
                #         f"('block_entries','=',False){tier_clause}]",
                #     )
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field,
                    self.env['account.analytic.account'],
                )

                if allowed_values:
                    node.set(
                        'domain',
                        f"[('id','child_of',{allowed_values.ids}),"
                        f"('plan_id','=',{plan.id}),"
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

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'budget.adjustment') or 'New'
        records = super().create(vals_list)
        records._sync_to_lines()
        return records

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get('skip_line_sync'):
            self._sync_to_lines()
        if vals.get('state') == 'pending_approval':
            self._check_balanced()
        if vals.get('state') == 'approved':
            self._create_t1_revision()


        return res

    def _validate_sub_groups(self):
        """Enforce sub group rules directly, reading the chapter from the
        account so it never relies on a possibly-stale stored compute.

        - between_chapters: TO and FROM must be in DIFFERENT sub groups.
        - everything else (incl. empty category): all TO/FROM lines must
          share the SAME sub group.
        """
        def _chapters(lines):
            # Read under sudo with show_parent_account=True so restricted
            # 2nd-tab accounts resolve without an access error.
            accounts = lines.mapped('account_id').sudo().with_context(
                show_parent_account=True)
            return accounts.mapped('account_chapter_id')

        for rec in self:
            recv_sg = _chapters(rec.receiving_line_ids)
            give_sg = _chapters(rec.giving_line_ids)
            all_sg = (recv_sg | give_sg).filtered(lambda s: s)
            if len(all_sg) < 2:
                continue

            if rec.budget_adjustment_category == 'between_chapters':
                if recv_sg & give_sg:
                    raise ValidationError(_(
                        "Chapter adjustments must move budget between "
                        "different Sub Groups. The TO and FROM accounts share "
                        "the same Sub Group."
                    ))
            else:
                if len(all_sg) > 1:
                    raise ValidationError(_(
                        "Line adjustments are only allowed within the same "
                        "Sub Group. The selected TO/FROM accounts belong to "
                        "different Sub Groups."
                    ))
    
    def _check_balanced(self):
        for rec in self:
            rounding = rec.currency_id.rounding or 0.01
            if float_compare(rec.total_required, rec.total_granted,
                            precision_rounding=rounding) != 0:
                raise ValidationError(_(
                    "The adjustment is not balanced. Total Receiving (%(r)s) must "
                    "equal Total Giving (%(g)s) before approval.",
                    r=rec.total_required, g=rec.total_granted,
                ))
            
    @api.constrains(
        'budget_adjustment_category',
        'receiving_line_ids.account_id',
        'giving_line_ids.account_id',
        'receiving_line_ids.account_chapter_id',
        'giving_line_ids.account_chapter_id',
    )
    def _check_sub_group_rule(self):
        self._validate_sub_groups()

    @api.constrains('giving_line_ids','giving_line_ids.distributed_budget',
                'giving_line_ids.account_id')
    def _check_giving_allocation(self):
        for rec in self:
            for line in rec.giving_line_ids:
                if line.account_id and not line.distributed_budget:
                    raise ValidationError(_(
                        "Account %s on the FROM tab has no allocation / T1 "
                        "distribution for this organisation and fiscal year, so "
                        "no budget can be reduced from it.",
                        line.account_display or line.account_id.code,
                    ))
                
    
    @api.constrains(
    'receiving_line_ids',
    'receiving_line_ids.distributed_budget',
    'receiving_line_ids.account_id',
    )
    def _check_receiving_allocation(self):
        for rec in self:
            for line in rec.receiving_line_ids:
                if line.account_id and not line.distributed_budget:
                    raise ValidationError(_(
                        "Account %s on the TO tab has no distributed budget for "
                        "this fiscal year and organisation, so it cannot receive an "
                        "adjustment.",
                        line.account_display or line.account_id.code,
                    ))

    # ------------------------------------------------------------------
    #  T1 distribution revision on approval (requirement 6)
    # ------------------------------------------------------------------
    def _get_t1_signed_deltas(self):
        """Return {account_id: signed_amount} for this adjustment.

        TO (receiving / 1st tab) lines contribute +additional_budget_granted,
        FROM (giving / 2nd tab) lines contribute -amount_granted.
        """
        self.ensure_one()
        deltas = {}
        for line in self.receiving_line_ids:
            if not line.account_id:
                continue
            deltas[line.account_id.id] = deltas.get(line.account_id.id, 0.0) \
                + (line.additional_budget_granted or 0.0)
        for line in self.giving_line_ids:
            if not line.account_id:
                continue
            deltas[line.account_id.id] = deltas.get(line.account_id.id, 0.0) \
                - (line.amount_granted or 0.0)
        return deltas

    # def _create_t1_revision(self):
    #     """For each approved adjustment, find the matching T1 distribution
    #     (same fiscal year + organisation), create a revision of it through the
    #     revision framework, post the adjusted amounts onto the matching lines
    #     and link the adjustment back to the new revision."""
    #     T1 = self.env['budget.distribution.t1'].sudo()
    #     Config = self.env['revision.config'].sudo()
    #     for adj in self:
    #         deltas = adj._get_t1_signed_deltas()
    #         if not deltas:
    #             continue

    #         t1 = T1.search([
    #             ('fiscal_year_id', '=', adj.fiscal_year_id.id),
    #             ('segment1', '=', adj.segment1.id),
    #             ('state', '=', 'approved'),
    #         ], order='id desc', limit=1)
    #         if not t1:
    #             # No approved T1 distribution to revise - skip silently so the
    #             # approval itself is not blocked. (A hard validation can be
    #             # added if the business requires one.)
    #             continue

    #         config = Config._get_for_model('budget.distribution.t1')
    #         if not config:
    #             continue

    #         # create_revision archives t1 and returns an act_window on the new
    #         # (active, draft) revision; grab it to post the adjustments.
    #         action = config.create_revision(t1)
    #         new_rev = T1.browse(action.get('res_id')) if action else T1

    #         if not new_rev:
    #             continue

    #         for t1_line in new_rev.distribution_line_ids:
    #             delta = deltas.get(t1_line.account_id.id)
    #             if delta:
    #                 t1_line.adjusted_amount = delta

    #         new_rev.write({
    #             'adjustment_id': adj.id,
    #             'adjustment_t1_id': False,
    #         })
    #     return True

    def _create_t1_revision(self):
        T1 = self.env['budget.distribution.t1'].sudo()
        T1Line = self.env['budget.distribution.t1.line'].sudo()
        Config = self.env['revision.config'].sudo()
        for adj in self:
            deltas = adj._get_t1_signed_deltas()
            if not deltas:
                continue

            # Primary: exact segment1 match.
            t1 = T1.search([
                ('fiscal_year_id', '=', adj.fiscal_year_id.id),
                ('segment1', '=', adj.segment1.id),
                ('state', '=', 'approved'),
            ], order='id desc', limit=1)

            # Fallback: no T1 at the adjustment's (child) segment1 -> find the
            # approved parent T1 that carries a distribution line on this child.
            line_segment1 = False
            if not t1 and adj.segment1:
                child_line = T1Line.search([
                    ('distribution_id.fiscal_year_id', '=', adj.fiscal_year_id.id),
                    ('distribution_id.state', '=', 'approved'),
                    ('distribution_id.active', '=', True),
                    ('segment1', '=', adj.segment1.id),
                    ('distribution_id.segment1', 'parent_of', adj.segment1.id),
                    ('distribution_id.segment1', '!=', adj.segment1.id),
                ], order='id desc', limit=1)
                if child_line:
                    t1 = child_line.distribution_id
                    line_segment1 = adj.segment1   # post onto child-segment lines only

            if not t1:
                continue

            config = Config._get_for_model('budget.distribution.t1')
            if not config:
                continue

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
                delta = deltas.get(t1_line.account_id.id)
                if not delta:
                    continue
                # In the parent-fallback case, only touch lines carrying the
                # adjustment's child segment1; exact-match case is unrestricted.
                if line_segment1 and t1_line.segment1 != line_segment1:
                    continue
                t1_line.adjusted_amount = delta

            new_rev.write({
                'adjustment_id': adj.id,
                'adjustment_t1_id': False,
            })
        return True
        
        

    def _sync_to_lines(self):
        for rec in self.with_context(
                skip_line_sync=True, show_parent_account=True):
            Line = rec.env['budget.adjustment.line']
            new_vals = []
            for from_line in rec.receiving_line_ids:
                if not from_line.account_id:
                    continue
                from_accounts = from_line.account_id.sudo().adjustment_from_ids
                for account in from_accounts:
                    if (
                        rec.budget_adjustment_category == 'between_chapters'
                        and account.account_chapter_id == from_line.account_id.account_chapter_id
                    ):
                        raise ValidationError(_(
                            "From Account '%(from_account)s' and To Account '%(to_account)s' belong to the same Group/Sub Group. Please check the account budget parameters configuration!"
                        ) % {
                            'from_account': account.display_name,
                            'to_account': from_line.account_id.display_name,
                            
                        })
                    exists = rec.giving_line_ids.filtered(
                        lambda g: g.account_id == account
                        and g.segment1 == from_line.segment1
                    )
                    if exists:
                        continue
                    distributed, allocated, unallocated = Line._get_allocated_figures(account, rec.fiscal_year_id, from_line.segment1,'giving')
                    account_sudo = account.with_context(show_parent_account=True)
                    commitment_amount = Line._get_commitment_amount(
                        account_sudo, rec.fiscal_year_id, from_line
                    )

                    new_vals.append({
                        'adjustment_id': rec.id,
                        'adjustment_type': 'giving',
                        'segment1': from_line.segment1.id
                        if from_line.segment1 else False,
                        'account_id': account.id,
                        'distributed_budget': distributed,
                        'allocated_budget': allocated,
                        'unallocated_budget': unallocated,
                        'commitment': commitment_amount,
                        'max_reduction_percent':account.sudo().max_reduction_percent,
                        'cumulative_reduction': Line._get_cumulative_reduction(
                            account, rec.fiscal_year_id,
                            from_line.segment1, rec),
                    })
            if new_vals:
                # Create under sudo so the (possibly restricted) FROM accounts
                # don't raise an access error; show_parent_account is carried
                # from rec.env so the parent-qualified label is built.
                Line.sudo().with_context(
                    show_parent_account=True).create(new_vals)


class BudgetAdjustmentLine(models.Model):
    _name = 'budget.adjustment.line'
    _description = 'Budget Adjustment Line'

    adjustment_id = fields.Many2one(
        'budget.adjustment',
        string='Budget Adjustment',
        required=True,
        ondelete='cascade',
        index=True,
    )
    adjustment_type = fields.Selection(
        selection=[
            ('receiving', 'Receiving'),
            ('giving', 'Giving'),
        ],
        string='Type',
        required=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='adjustment_id.currency_id',
        store=True,
        readonly=True,
    )

    # --- Organisation / economic segments ---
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
    # account_group_id = fields.Many2one(
    #     related='account_id.chapter_group_id', string='Group')
    # account_chapter_id = fields.Many2one(
    #     related='account_id.account_chapter_id', string='Sub Group')
    account_id = fields.Many2one(
        'account.account',
        string='Account',
        required=True,
    )
    account_chapter_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_account_chapter_id',
        store=True,
        help='Sub Group of the account, fetched under sudo so it also '
            'populates for restricted 2nd-tab accounts without an access error.',
    )
    account_display = fields.Char(
        string='Account',
        compute='_compute_account_display',
        store=True,
        help='Account label fetched with elevated rights so it can be shown '
             'even when the account is not directly readable by the user '
             '(e.g. multi-company restricted FROM accounts on the 2nd tab).',
    )

    # --- Shared figures ---
    distributed_budget = fields.Monetary(
        string='Distributed Budget', currency_field='currency_id')
    allocated_budget = fields.Monetary(
        string='Allocated Budget', currency_field='currency_id')
    available_space = fields.Monetary(
        string='Available Amount',
        compute='_compute_available_space',
        store=True,
        currency_field='currency_id',
    )

    # --- Receiving (increase) columns ---
    budget_balance = fields.Monetary(
        string='Un-allocated Budget',
        compute='_compute_balances',
        store=True,
        currency_field='currency_id',
        help='Distributed Budget less Allocated Budget (a - b).',
    )
    max_increase_percent = fields.Float(
        string='Maximum Increase (%)', digits=(16, 2),
        help='Fetched from the Maximum Budget Increase (%) on the account.')
    max_increase_value = fields.Monetary(
        string='Maximum Increase (Value)',
        compute='_compute_max_increase_value',
        store=True,
        currency_field='currency_id',
        help='Maximum Increase (%) of the Distributed Budget.')
    cumulative_increase = fields.Monetary(
        string='Cumulative Increase', currency_field='currency_id')
    additional_budget_requested = fields.Monetary(
        string='Additional Budget Requested', currency_field='currency_id')
    additional_budget_granted = fields.Monetary(
        string='Additional Budget Granted',
        currency_field='currency_id',
        help='Lesser of Additional Budget Requested and Available Space.')

    # --- Giving (reduction) columns ---
    unallocated_budget = fields.Monetary(
        string='Un-allocated Budget', currency_field='currency_id',
        help='Fetched from the Un-allocated Budget Amount on the allocated '
             'lines.')
    max_reduction_percent = fields.Float(
        string='Maximum Reduction (%)', digits=(16, 2),
        help='Fetched from the Maximum Budget Reduction (%) on the account.')
    max_reduction_value = fields.Monetary(
        string='Maximum Reduction (Value)',
        compute='_compute_max_reduction_value',
        store=True,
        currency_field='currency_id',
        help='Maximum Reduction (%) of the Distributed Budget.')
    cumulative_reduction = fields.Monetary(
        string='Cumulative Reduction', currency_field='currency_id')
    amount_required = fields.Monetary(
        string='Amount Required', currency_field='currency_id')
    amount_granted = fields.Monetary(
        string='Amount Granted',
        currency_field='currency_id')
    commitment = fields.Monetary(
        string='Commitment Amount',
        currency_field='currency_id',
    )
        
    @api.depends('account_id')
    def _compute_account_chapter_id(self):
        for line in self:
            line.account_chapter_id = line.account_id.sudo().with_context(
                show_parent_account=True).account_chapter_id
    
    # @api.depends('amount_required', 'available_space')
    # def _compute_amount_granted(self):
    #     # Granted = lesser of Amount Required and Available Space.
    #     for line in self:
    #         line.amount_granted = min(
    #             line.amount_required or 0.0,
    #             line.available_space or 0.0,
    #         )
    
    
    @api.onchange('amount_required', 'available_space')
    def _onchange_amount_granted(self):
        for line in self:
            line.amount_granted = min(
                line.amount_required or 0.0,
                line.available_space or 0.0,
            )

    @api.depends('account_id')
    def _compute_account_display(self):
        # Build the account label under elevated rights so the 2nd-tab FROM
        # accounts (which may be unreadable to the current user) still show a
        # readable label without triggering an Access Error.
        for line in self:
            account = line.account_id.sudo()
            if account:
                line.account_display = account.with_context(
                    show_parent_account=True).display_name
            else:
                line.account_display = False

    @api.depends('distributed_budget', 'allocated_budget')
    def _compute_balances(self):
        for line in self:
            line.budget_balance = (line.distributed_budget or 0.0) \
                - (line.allocated_budget or 0.0)

    @api.depends('distributed_budget', 'max_increase_percent')
    def _compute_max_increase_value(self):
        # Maximum Increase (Value) = Maximum Increase (%) of Distributed Budget.
        for line in self:
            line.max_increase_value = (line.distributed_budget or 0.0) \
                * (line.max_increase_percent or 0.0) / 100.0

    @api.depends('distributed_budget', 'max_reduction_percent')
    def _compute_max_reduction_value(self):
        # Maximum Reduction (Value) = Maximum Reduction (%) of Distributed
        # Budget.
        for line in self:
            line.max_reduction_value = (line.distributed_budget or 0.0) \
                * (line.max_reduction_percent or 0.0) / 100.0

    # @api.depends(
    #     'adjustment_type',
    #     'max_increase_value', 'cumulative_increase',
    #     'max_reduction_value', 'cumulative_reduction',
    # )
    # def _compute_available_space(self):
    #     # Receiving (FROM): Maximum Increase (Value) - Cumulative Increase.
    #     # Giving (TO): interim symmetric formula until the TO rules are
    #     # finalised (Maximum Reduction (Value) - Cumulative Reduction).
    #     for line in self:
    #         if line.adjustment_type == 'giving':
    #             line.available_space = (line.max_reduction_value or 0.0) \
    #                 - (line.cumulative_reduction or 0.0)
    #         else:
    #             line.available_space = (line.max_increase_value or 0.0) \
    #                 - (line.cumulative_increase or 0.0)

    @api.depends(
        'adjustment_type',
        'max_increase_value', 'cumulative_increase',
        'max_reduction_value', 'cumulative_reduction',
        'unallocated_budget',
    )
    def _compute_available_space(self):
        for line in self:
            if line.adjustment_type == 'giving':
                # Bounded by the reduction limit AND the budget actually free.
                line.available_space = min(
                    (line.max_reduction_value or 0.0)
                    - (line.cumulative_reduction or 0.0),
                    line.unallocated_budget or 0.0,
                )
            else:
                line.available_space = (line.max_increase_value or 0.0) \
                    - (line.cumulative_increase or 0.0)
    
    @api.constrains('receiving_line_ids.account_id', 'giving_line_ids.account_id')
    def _check_same_parent(self):
        for rec in self:
            # Same-parent rule only applies to line-level adjustments;
            # chapter-level adjustments move budget across parents by design.
            if rec.budget_adjustment_category != 'between_lines':
                continue
            accounts = (rec.receiving_line_ids | rec.giving_line_ids) \
                .mapped('account_id').sudo()
            parents = accounts.mapped('parent_id')   # <-- confirm field name
            if len(parents) > 1:
                raise ValidationError(_(
                    "Transfers are only allowed between accounts that share the "
                    "same parent account. The selected TO/FROM accounts belong to "
                    "different parents."
                ))

    # @api.depends('additional_budget_requested', 'available_space')
    # def _compute_additional_budget_granted(self):
    #     # Granted = lesser of Additional Budget Requested and Available Space.
    #     for line in self:
    #         line.additional_budget_granted = min(
    #             line.additional_budget_requested or 0.0,
    #             line.available_space or 0.0,
    #         )
    
    @api.onchange('additional_budget_requested', 'available_space')
    def _onchange_additional_budget_granted(self):
        for line in self:
            line.additional_budget_granted = min(
                line.additional_budget_requested or 0.0,
                line.available_space or 0.0,
            )

    @api.model
    def _get_allocated_figures(self, account, fiscal_year, segment1,adjustment_type='receiving'):
        if not account:
            return 0.0, 0.0, 0.0
        domain = [('account_id', '=', account.id)]
        if fiscal_year:
            domain.append(('allocation_id.fiscal_year_id', '=', fiscal_year.id))
        if segment1:
            domain.append(('segment1', '=', segment1.id))
        domain += [
            ('allocation_id.state', '=', 'approved'),
            ('allocation_id.active', '=', True),
        ]
        allocated_lines = self.env['allocated.line'].sudo().search(domain)
        dist_domain = [('account_id', '=', account.id)]
        if fiscal_year:
            dist_domain.append(('distribution_id.fiscal_year_id', '=', fiscal_year.id))
        if segment1:
            dist_domain.append(('segment1', '=', segment1.id))
        dist_domain += [
            ('distribution_id.state', '=', 'approved'),
            ('distribution_id.active', '=', True),
            ('line_type', 'in', ['income', 'expense']),
        ]
        dist_lines = self.env['budget.distribution.t1.line'].sudo().search(dist_domain)
        distributed = sum(dist_lines.mapped('revised_distribution'))
        # distributed = sum(allocated_lines.mapped('final_distributed_amount'))
        if adjustment_type == 'giving':
            allocated = sum(allocated_lines.mapped('actual_spent_amount'))
            unallocated = sum(
                allocated_lines.mapped('unallocated_budget_amount'))
        else:
            allocated = sum(allocated_lines.mapped('allocated_budget_amount'))
            unallocated = 0.0
        return distributed, allocated, unallocated

    @api.model
    def _get_commitment_amount(self, account, fiscal_year, line):
        """Same logic as budget.allocation's commitment fetch: sum 'encum'
        from budget.lines where the parent budget is approved, for the same
        fiscal year, same account, and an EXACT match on all 10 segments."""
        if not account or not fiscal_year:
            return 0.0

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        domain = [
            ('budget_id.fiscal_year_id', '=', fiscal_year.id),
            ('budget_id.state', '=', 'approved'),
            ('account_id', '=', account.id),
        ]
        for fname in segment_fields:
            seg = line[fname]
            domain.append((fname, '=', seg.id if seg else False))

        budget_lines = self.env['budget.lines'].sudo().search(domain)
        return sum(budget_lines.mapped('encum'))
    
    @api.model
    def _get_cumulative_increase(self, account, fiscal_year, segment1,
                                 exclude_adjustment=None):
        # Sum the Additional Budget Grants from approved adjustments made
        # previously for the same account, fiscal year and Segment 1 (the
        # current document is excluded). Multiple prior adjustments are summed.
        if not account:
            return 0.0
        domain = [
            ('adjustment_type', '=', 'receiving'),
            ('account_id', '=', account.id),
            ('adjustment_id.state', '=', 'approved'),
        ]
        if fiscal_year:
            domain.append(
                ('adjustment_id.fiscal_year_id', '=', fiscal_year.id))
        if segment1:
            domain.append(('segment1', '=', segment1.id))
        if exclude_adjustment and isinstance(exclude_adjustment.id, int):
            domain.append(('adjustment_id', '!=', exclude_adjustment.id))
        lines = self.sudo().search(domain)
        return sum(lines.mapped('additional_budget_granted'))

    def _get_cumulative_reduction(self, account, fiscal_year, segment1,
                                  exclude_adjustment=None):
        # Sum the Amount Granted from approved giving lines of previous
        # adjustments for the same account, fiscal year and Segment 1 (the
        # current document is excluded). Mirror of _get_cumulative_increase:
        # how much has already been reduced/borrowed from this account before.
        if not account:
            return 0.0
        domain = [
            ('adjustment_type', '=', 'giving'),
            ('account_id', '=', account.id),
            ('adjustment_id.state', '=', 'approved'),
        ]
        if fiscal_year:
            domain.append(
                ('adjustment_id.fiscal_year_id', '=', fiscal_year.id))
        if segment1:
            domain.append(('segment1', '=', segment1.id))
        if exclude_adjustment and isinstance(exclude_adjustment.id, int):
            domain.append(('adjustment_id', '!=', exclude_adjustment.id))
        lines = self.sudo().search(domain)
        return sum(lines.mapped('amount_granted'))

    @api.onchange('account_id', 'segment1')
    def _onchange_fetch_allocated_figures(self):
        for line in self:
            if not line.account_id:
                line.distributed_budget = 0.0
                line.allocated_budget = 0.0
                line.unallocated_budget = 0.0
                line.max_increase_percent = 0.0
                line.max_reduction_percent = 0.0
                line.cumulative_increase = 0.0
                line.cumulative_reduction = 0.0
                line.commitment = 0.0
                continue
            account = line.account_id.sudo()

            line.max_increase_percent = account.max_increase_percent
            line.max_reduction_percent = account.max_reduction_percent
            fiscal_year = line.adjustment_id.fiscal_year_id
            distributed, allocated, unallocated = self._get_allocated_figures(
                line.account_id, fiscal_year, line.segment1,
                line.adjustment_type,
            )
            line.distributed_budget = distributed
            line.allocated_budget = allocated

            account_sudo = line.account_id.with_context(
                show_parent_account=True
            ).sudo()
            line.commitment = self._get_commitment_amount(
                account_sudo, fiscal_year, line
            )

            if line.adjustment_type == 'giving':
                line.unallocated_budget = unallocated
                line.cumulative_reduction = self._get_cumulative_reduction(
                    line.account_id, fiscal_year, line.segment1,
                    line.adjustment_id,
                )
            else:
                line.cumulative_increase = self._get_cumulative_increase(
                    line.account_id, fiscal_year, line.segment1,
                    line.adjustment_id,
                )