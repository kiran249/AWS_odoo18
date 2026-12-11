import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AdvanceBudget(models.Model):
    _name = 'advance.budget'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin']
    _description = 'Advance Budget'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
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
        required=True,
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
    # Background category used to scope budget types / defaults for this menu.
    budget_category = fields.Selection(
        selection=[
            ('general_budget', 'Resource Envelope'),
            ('extra_budgetary_funds', 'Extra Budgetary Funds'),
            ('technical_budget', 'Technical Budget'),
            ('advance_budget', 'Advance Budget'),
        ],
        string='Budget Category',
        default='advance_budget',
        store=True,
    )
    # Optional filter. When set, only the chosen ceiling types are fetched.
    # When empty, every ceiling type mapped on the Advance Budget budget
    # types is fetched.
    budget_ceiling_type_ids = fields.Many2many(
        'budget.ceiling.type',
        'advance_budget_ceiling_type_rel',
        'advance_budget_id',
        'ceiling_type_id',
        string='Expenditure types',
        domain=lambda self: [
            ('id', 'in', self.env['budget.type'].search(
                [('show_in', '=', 'advance_budget')]
            ).mapped('budget_ceiling_type_ids').ids)
        ],
    )

    # In class AdvanceBudget, after currency_id field (~line 41)
    advance_percentage = fields.Float(
        string='Advance Percentage (%)',
        default=100 / 12,  # ~8.333, equivalent to 1/12
        required=True,
    )
    advance_budget_line_ids = fields.One2many(
        'advance.budget.line',
        'advance_budget_id',
        string='Advance Budget Lines',
    )

    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id(self):
        # An advance budget is only meant for a fiscal year whose budget has
        # NOT yet been approved. If the mapped fiscal year is already approved,
        # block the selection; otherwise allow the user to proceed.
        if self.fiscal_year_id and self.fiscal_year_id.is_budget_approved:
            raise ValidationError(_(
                "The budget for fiscal year '%(fy)s' is already approved. "
                "An advance budget cannot be created for an approved "
                "fiscal year.",
                fy=self.fiscal_year_id.display_name,
            ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code('advance.budget')
                vals['name'] = seq or _('New')
        return super().create(vals_list)
    

    # def _fetch_advance_spent(self, line, segment_fields):
    #     self.ensure_one()

    #     domain = [
    #         ('move_line_id', '!=', False),
    #         ('before_budget_approval', '=', True),
    #         ('general_account_id', '=', line.account_id.id),
    #         ('date', '>=', self.fiscal_year_id.date_from),
    #         ('date', '<=', self.fiscal_year_id.date_to),
    #     ]

    #     for field_name in segment_fields:
    #         segment = line[field_name]
    #         if segment:
    #             domain.append(
    #                 (f'move_line_id.move_id.{field_name}', '=', segment.id)
    #             )
    #     analytic_items = self.env['account.analytic.line'].search(domain)
    #     return abs(sum(analytic_items.mapped('amount')))

    def action_fetch_data(self):
        """Fetch Advance Budget Lines from the State Budget Statement.

        The ceiling types considered are those mapped on the budget types
        whose ``show_in`` is set to ``advance_budget``. If the form's own
        ``budget_ceiling_type_ids`` filter is set, the universe is narrowed
        to those ceiling types only. Revenue and expenditure lines of the
        consolidated State Budget Statement for the fiscal year are used.
        """
        self.ensure_one()

        # Always rebuild the lines from scratch.
        self.advance_budget_line_ids.unlink()

        if not self.fiscal_year_id:
            return

        # Ceiling types mapped on Advance Budget budget types, together with
        # the sub groups each ceiling type is allowed to pull.
        budget_types = self.env['budget.type'].search(
            [('show_in', '=', 'advance_budget')]
        )
        allowed_ceiling_types = budget_types.mapped('budget_ceiling_type_ids')

        # Narrow down to the form filter when it is set.
        if self.budget_ceiling_type_ids:
            allowed_ceiling_types &= self.budget_ceiling_type_ids

        if not allowed_ceiling_types:
            return

        # ceiling_type_id -> set(sub group ids). When a ceiling type has sub
        # groups mapped, only lines whose Sub Group is in that set are fetched.
        ceiling_sub_groups = {}
        for bt in budget_types:
            sub_group_ids = set(bt.account_chapter_ids.ids)
            for ct in bt.budget_ceiling_type_ids:
                ceiling_sub_groups.setdefault(ct.id, set()).update(sub_group_ids)

        # Organization scope: Segment 1 and its children.
        allowed_org_ids = set()
        if self.segment1:
            allowed_org_ids = set(self.env['account.analytic.account'].search(
                [('id', 'child_of', self.segment1.id)]
            ).ids)

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
            ('state', '=', 'approved'),
            ('active', '=', True),

        ])

        line_vals = []
        for statement in statements:
            statement_lines = list(statement.revenue_line_ids) + list(
                statement.expenditure_line_ids
            )
            for line in statement_lines:
                if not line.segment1 or not line.account_id:
                    continue

                ceiling_type = line.budget_ceiling_type_id
                if ceiling_type not in allowed_ceiling_types:
                    continue

                if allowed_org_ids and line.segment1.id not in allowed_org_ids:
                    continue

                account = line.account_id
                allowed_sgs = ceiling_sub_groups.get(ceiling_type.id, set())
                if allowed_sgs and not self._sub_group_allowed(
                    account, None, allowed_sgs
                ):
                    continue

                # advance_spent = self._fetch_advance_spent(
                #     line,
                #     segment_fields
                # )

                vals = {
                    'advance_budget_id': self.id,
                    'budget_ceiling_type_id': ceiling_type.id,
                    'account_id': account.id,
                    'planned_amount': line.fy_approved or 0.0,
                    'actual_amount': self._fetch_actual_amount(
                        line, segment_fields
                    ),
                    # 'advance_spent': advance_spent
                }
                print("-------------vals-------------------",vals)
                for fname in segment_fields:
                    seg = line[fname]
                    vals[fname] = seg.id if seg else False
                line_vals.append(vals)

        if line_vals:
            self.env['advance.budget.line'].create(line_vals)
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Data Fetched'),
                    'message': _(
                        'No matching State Budget Statement lines were found '
                        'for the fiscal year, organization, ceiling types and '
                        'allowed sub groups configured on the Advance Budget '
                        'budget type(s).'
                    ),
                    'type': 'warning',
                    'sticky': False,
                },
            }

    # def _fetch_actual_amount(self, line, segment_fields):
    #     """Actual amount for a statement line.
    #
    #     Computed exactly like the approved budget revenue 'advance spent':
    #     the absolute sum of analytic lines flagged ``before_budget_approval``
    #     whose move matches the statement line's segments.
    #     """
    #     print("--------------_fetch_actual_amount-----------------")
    #     domain = [
    #         ('move_line_id', '!=', False),
    #         ('before_budget_approval', '=', True),
    #         ('general_account_id', '=', line.account_id.id),
    #         ('amount', '<', 0),
    #         ('date', '>=', self.fiscal_year_id.date_from),
    #         ('date', '<=', self.fiscal_year_id.date_to),
    #     ]
    #     for fname in segment_fields:
    #         seg = line[fname]
    #         if seg:
    #             domain.append(
    #                 (f'move_line_id.move_id.{fname}', '=', seg.id)
    #             )
    #     print("--------------domain-----------------",domain)
    #     analytic_items = self.env['account.analytic.line'].search(domain)
    #     print("------------------analytic_items---------------------",analytic_items)
    #
    #     return abs(sum(analytic_items.mapped('amount')))
    
    def _fetch_actual_amount(self, line, segment_fields):
        previous_fy = self.env['account.fiscal.year'].search(
            [('date_to', '<', self.fiscal_year_id.date_from)],
            order='date_to desc',
            limit=1,
        )
    
        if not previous_fy:
            return 0.0
    
        domain = [
            ('move_line_id', '!=', False),
            # ('before_budget_approval', '=', True),
            ('general_account_id', '=', line.account_id.id),
            ('amount', '<', 0),
            ('date', '>=', previous_fy.date_from),
            ('date', '<=', previous_fy.date_to),
        ]
    
        for fname in segment_fields:
            seg = line[fname]
            if seg:
                domain.append(
                    (f'move_line_id.move_id.{fname}', '=', seg.id)
                )
    
        analytic_items = self.env['account.analytic.line'].search(domain)
        return abs(sum(analytic_items.mapped('amount')))

    def _sub_group_allowed(self, account, l1, allowed_sgs):
        """Return True when the account's sub group is one of the allowed
        sub groups. The sub group is read from the account itself
        (account.account_chapter_id), falling back to the L1 line's own
        sub chapter when an L1 line is provided.
        """
        sub_group = False
        if account:
            sub_group = account.with_context(
                show_parent_account=True
            ).account_chapter_id
        if not sub_group and l1:
            sub_group = l1.account_sub_chapter_id
        return bool(sub_group) and sub_group.id in allowed_sgs

    # Copied from budget.planning.get_views: dynamically filters segment columns
    # in the embedded line list based on the company's allowed analytic plans,
    # and sets a per-user allowed-domain on each visible segment field.
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res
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
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res


class AdvanceBudgetLine(models.Model):
    _name = 'advance.budget.line'
    _description = 'Advance Budget Line'

    advance_budget_id = fields.Many2one(
        'advance.budget',
        string='Advance Budget',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='advance_budget_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='advance_budget_id.currency_id',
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
    actual_amount = fields.Monetary(
        string='Actual Amount',
        currency_field='currency_id',
    )
    planned_amount = fields.Monetary(
        string='Planned Amount',
        currency_field='currency_id',
    )
    advance_amount = fields.Monetary(
        string='Advance Requested',
        currency_field='currency_id',
    )

    computed_advance_amount = fields.Monetary(
        string='Computed Advance Amount',
        currency_field='currency_id',
        compute='_compute_computed_advance_amount',
        store=True,
    )

    advance_spent = fields.Monetary(
        string='Advance Spent',
        currency_field='currency_id',
        compute="_compute_advance_spent"
    )
    balance = fields.Monetary(string="Balance", compute="_compute_balance")

    # Dynamic, year-based column labels (mirrors budget.preparation.l1).
    label_actual_amount = fields.Char(compute='_compute_fy_labels')
    label_planned_amount = fields.Char(compute='_compute_fy_labels')
    label_advance_amount = fields.Char(compute='_compute_fy_labels')
    label_computed_advance_amount = fields.Char(compute='_compute_fy_labels')

    @api.depends('actual_amount', 'advance_budget_id.advance_percentage')
    def _compute_computed_advance_amount(self):
        for rec in self:
            pct = rec.advance_budget_id.advance_percentage or 0.0
            rec.computed_advance_amount = (rec.actual_amount or 0.0) * (pct / 100.0)


    @api.onchange('advance_amount', 'computed_advance_amount')
    def _onchange_check_advance_amount(self):
        max_advance = self.computed_advance_amount or 0.0
        if self.currency_id:
            compare = self.currency_id.compare_amounts(
                self.advance_amount or 0.0, max_advance
            )
        else:
            compare = (
                1 if (self.advance_amount or 0.0) > max_advance
                else (-1 if (self.advance_amount or 0.0) < max_advance else 0)
            )
        if compare > 0:
            raise ValidationError(_(
                "Advance Requested (%(advance)s) cannot exceed the "
                "Computed Advance Amount (%(computed)s).",
                advance=self.advance_amount,
                computed=max_advance,
            ))
    
    
    # @api.constrains('advance_amount', 'actual_amount')
    # def _check_advance_amount(self):
    #     for rec in self:
    #         max_advance = (rec.actual_amount or 0.0) / 12.0
    #         if rec.currency_id:
    #             compare = rec.currency_id.compare_amounts(
    #                 rec.advance_amount, max_advance
    #             )
    #         else:
    #             compare = (
    #                 1 if rec.advance_amount > max_advance
    #                 else (-1 if rec.advance_amount < max_advance else 0)
    #             )
    #         if compare > 0:
    #             fy = rec.advance_budget_id.fiscal_year_id
    #             prev_year = False
    #             if fy:
    #                 if fy.date_from:
    #                     prev_year = fy.date_from.year - 1
    #                 elif fy.date_to:
    #                     prev_year = fy.date_to.year - 1
    #             actual_label = (
    #                 _("%(year)s Actual Amount", year=prev_year)
    #                 if prev_year else _("Actual Amount")
    #             )
    #             raise ValidationError(_(
    #                 "Advance Requested (%(advance)s) cannot exceed 1/12 of "
    #                 "the %(actual_label)s (%(max)s).",
    #                 advance=rec.advance_amount,
    #                 actual_label=actual_label,
    #                 max=max_advance,
    #             ))

    @api.depends('advance_budget_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.advance_budget_id.fiscal_year_id
            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year
            if year:
                rec.label_actual_amount           = _("%s Actual Amount(Practical)",  year - 1)
                rec.label_planned_amount          = _("%s Planned Amount",            year)
                rec.label_advance_amount          = _("%s Advance Requested",         year)
                rec.label_computed_advance_amount = _("%s Computed Advance Amount",   year)
            else:
                rec.label_actual_amount           = _("Actual Amount (Practical)")
                rec.label_planned_amount          = _("Planned Amount")
                rec.label_advance_amount          = _("Advance Requested")
                rec.label_computed_advance_amount = _("Computed Advance Amount")
                
                
    
    @api.depends(
    'account_id',
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
    'advance_budget_id.fiscal_year_id'
    )
    def _compute_advance_spent(self):
        for rec in self:
            rec.advance_spent = 0.0
    
            fiscal_year = rec.advance_budget_id.fiscal_year_id
            if not fiscal_year or not rec.account_id:
                continue
    
            domain = [
                ('before_budget_approval', '=', True),
                ('general_account_id', '=', rec.account_id.id),
                ('date', '>=', fiscal_year.date_from),
                ('date', '<=', fiscal_year.date_to),
                ('amount', '<', 0)
            ]      
            for i in range(1, 11):
                seg_field = f'segment{i}'
                seg_val = getattr(rec, seg_field, False)
    
                if seg_val:
                    domain.append(
                        (f'move_line_id.move_id.{seg_field}', '=', seg_val.id)
                    )
                else:
                    domain.append(
                        (f'move_line_id.move_id.{seg_field}', '=', False)
                    )
    
            analytic_lines = self.env['account.analytic.line'].search(domain)   
            rec.advance_spent = abs(sum(analytic_lines.mapped('amount')))
            
            
            
            
    @api.depends('advance_amount', 'advance_spent')
    def _compute_balance(self):
        for rec in self:
            rec.balance = rec.advance_amount - rec.advance_spent

    
    @api.constrains('account_id', 'advance_budget_id')
    def _check_account_in_previous_approved_budget(self):
        for rec in self:
            if not rec.account_id or not rec.advance_budget_id.fiscal_year_id:
                continue
            fy = rec.advance_budget_id.fiscal_year_id
            previous_fy = self.env['account.fiscal.year'].search(
                [('date_to', '<', fy.date_from)],
                order='date_to desc', limit=1,
            )
            if not previous_fy:
                continue
            if not self.env['approved.budget'].search_count([
                ('fiscal_year_id', '=', previous_fy.id),
                ('state', '=', 'approved'),
                ('active', '=', True),
            ]):
                continue
            approved_codes = self.env['approved.budget.line'].sudo().search([
                ('approved_budget_id.fiscal_year_id', '=', previous_fy.id),
                ('approved_budget_id.state', '=', 'approved'),
                ('approved_budget_id.active', '=', True),
            ]).with_context(show_parent_account=True).mapped('account_id.code')
            approved_prefixes = {(c or '').rstrip('0') for c in approved_codes}
            approved_prefixes.discard('')
            acc_code = rec.account_id.sudo().with_context(
                show_parent_account=True
            ).code or ''
            if not any(acc_code.startswith(p) for p in approved_prefixes):
                raise ValidationError(_(
                    "Account '%(acc)s' (or any of its parents) has no "
                    "approved budget for the previous year (%(fy)s), "
                    "so it can't be selected in the advance budget.",
                    acc=rec.account_id.display_name,
                    fy=previous_fy.display_name,
                ))
