import json
from lxml import etree

from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class BudgetContingency(models.Model):
    _name = 'budget.contingency'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Budget Contingency'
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
    contingency_to_ids = fields.One2many(
        'budget.contingency.to.line',
        'contingency_id',
        string='To',
    )

    contingency_from_ids = fields.One2many(
        'budget.contingency.from.line',
        'contingency_id',
        string='From',
    )
    
    journal_entry_ids = fields.One2many('account.move','contingency_id',string='Journal Entries',)
    journal_entry_count = fields.Integer(compute='_compute_journal_entry_count')

    type = fields.Selection(selection=[
        ('contingency', 'Contingency'),
        ('emergency', 'Emergency'),
    ],
    string='Type')

    emergency_balance = fields.Monetary(string="Emergency Balance",compute="_compute_emergency_balance",store=False)
    
    notes = fields.Html(string="Notes")


    
    def _compute_journal_entry_count(self):
        for rec in self:
            rec.journal_entry_count = len(rec.journal_entry_ids)
            
    
    def action_view_journal_entries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Journal Entries'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('contingency_id', '=', self.id)],
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'budget.contingency'
                ) or _('New')
        return super().create(vals_list)

    def action_fetch_contingency_to(self):
        self.ensure_one()

        self.contingency_to_ids.unlink()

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
            )

            for line in lines:

                allocated_budget = line.planned_amount
                distributed_budget = line.approved_amount


                vals_list.append((0, 0, {
                    'budget_distribution_id': line.id,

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
                    'budget_balance' : abs(allocated_budget - distributed_budget)

                }))

        self.write({
            'contingency_to_ids': vals_list
        })

    
        
        
    
    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'approved':
            self._create_t1_revision()
            self._create_contingency_journal_entry()
    
        return res
    
    def _get_t1_signed_deltas(self):
        self.ensure_one()
        deltas = {}
    
        for line in self.contingency_to_ids:
            if not line.account_id:
                continue
    
            amount = line.additional_budget_granted or 0.0  
            if amount:
                deltas[line.account_id.id] = \
                    deltas.get(line.account_id.id, 0.0) + amount
                      
        return deltas
    
    
    def _create_t1_revision(self):
        T1 = self.env['budget.distribution.t1'].sudo()
        Config = self.env['revision.config'].sudo()
    
        for surrender in self: 
            if surrender.type == 'emergency':
                continue
            deltas = surrender._get_t1_signed_deltas()
              
            if not deltas:
                continue
    
            t1 = T1.search([
                ('fiscal_year_id', '=', surrender.fiscal_year_id.id),
                ('segment1', '=', surrender.segment1.id),
                ('state', '=', 'approved'),
            ], order='id desc', limit=1)
    
            if not t1:
                raise ValidationError(_(
                    "No Approved Budget Distribution T1 record was found for Fiscal Year '%s' "
                    "and Segment '%s'"
                ) % (
                    surrender.fiscal_year_id.display_name,
                    surrender.segment1.display_name,
                ))
    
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
            
    
            if not new_rev:
                continue
    
            for t1_line in new_rev.distribution_line_ids:
                delta = deltas.get(t1_line.account_id.id)
                if delta:
                    t1_line.adjusted_amount = delta
    
            new_rev.adjustment_id = surrender.id
            
    
        return True

   

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        # one search; map segment field -> plan, and find the source-of-fund segment
        plans = self.env['account.analytic.plan'].search([])
        plan_by_field = {p.segments: p for p in plans if p.segments}
        source_fund_field = next(
            (p.segments for p in plans if p.source_of_fund and p.segments),
            False,
        )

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
                        "//field[@name='contingency_to_ids']//field[@name='segment1']"
                    ))
                    |
                    set(arch.xpath(
                        "//field[@name='contingency_from_ids']//field[@name='segment1']"
                    ))
                )

            for node in arch.xpath("//field"):
                field_name = node.get('name')

                if not field_name or not field_name.startswith('segment'):
                    continue

                plan = plan_by_field.get(field_name)

                if not plan or plan not in company_allowed_plans:
                    if view_type == 'list':
                        node.set('column_invisible', '1')
                    else:
                        node.set('invisible', '1')
                    continue

                node.set('string', plan.name or field_name.capitalize())

                # Extra domain clauses that must be preserved regardless of
                # hierarchy source (header selection vs. allowed-ids vs. plan fallback)
                extra_parts = []
                if source_fund_field and field_name == source_fund_field:
                    extra_parts.append("('is_contingency_fund','=',True)")
                if field_name == 'segment1' and node.xpath(
                    "ancestor::field[@name='contingency_from_ids']"
                ):
                    extra_parts.append("('is_mof','=',True)")

                # Line-level segment1: header segment + descendants, keep extras
                if view_type == 'form' and node in line_segment1_nodes:
                    domain_parts = [
                        "('id','child_of',parent.segment1)",
                        "('block_entries','=',False)",
                    ] + extra_parts
                    node.set('domain', "[%s]" % ",".join(domain_parts))
                    continue

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user,
                    allowed_field,
                    self.env['account.analytic.account'],
                )
                allowed_ids = allowed_values.ids

                domain_parts = []
                if allowed_ids:
                    domain_parts.append(f"('id','child_of',{allowed_ids})")
                else:
                    domain_parts.append(f"('plan_id','=',{plan.id})")

                domain_parts.append("('block_entries','=',False)")
                domain_parts.extend(extra_parts)

                node.set('domain', "[%s]" % ",".join(domain_parts))

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    
    
    
    # def _create_contingency_journal_entry(self):
    #     Move = self.env['account.move'].with_context(show_parent_account=True)
    
    #     contingency_journal = self.env['account.journal'].search([
    #         ('is_contingency', '=', True)
    #     ], limit=1)
    
    #     if not contingency_journal:
    #         raise ValidationError(_("Please configure a Contingency Journal."))
    
    #     for rec in self:
    #         line_vals = []
    #         total_amount = 0.0
    
    #         # Debit budget accounts
    #         for line in rec.contingency_to_ids:
    #             amount = line.additional_budget_granted or 0.0
    #             if not amount:
    #                 continue
    
    #             total_amount += amount
    
    #             line_vals.append((0, 0, {
    #                 'name': rec.name,
    #                 'account_id': line.account_id.id,
    #                 'debit': amount,
    #                 'credit': 0.0,
    #             }))
    
    #         if not total_amount:
    #             continue
    
    #         contingency_line = rec.contingency_from_ids.filtered(
    #             lambda l: l.account_id and l.account_id.is_contingency
    #         )[:1]
    
    #         if not contingency_line:
    #             raise ValidationError(_("No contingency account found."))
            
    #         today = fields.Date.to_date(fields.Date.context_today(self))
    #         move_date = today.replace(year=rec.fiscal_year_id.date_from.year)
    
    #         line_vals.append((0, 0, {
    #             'name': rec.name,
    #             'account_id': contingency_line.account_id.id,
    #             'debit': 0.0,
    #             'credit': total_amount,
                
    #         }))
    
    #         move = Move.create({
    #             'journal_id': contingency_journal.id,
    #             'date': move_date,
    #             'ref': rec.name,
    #             'contingency_bill_fetched': True,
    #             'contingency_id': rec.id,
    #             'segment1': contingency_line.segment1.id,
    #             'segment2': contingency_line.segment2.id,
    #             'segment3': contingency_line.segment3.id,
    #             'segment4': contingency_line.segment4.id,
    #             'segment5': contingency_line.segment5.id,
    #             'segment6': contingency_line.segment6.id,
    #             'segment7': contingency_line.segment7.id,
    #             'segment8': contingency_line.segment8.id,
    #             'segment9': contingency_line.segment9.id,
    #             'segment10': contingency_line.segment10.id,
    #             'line_ids': line_vals,
    #         })
    
    #         move.action_post()

    def _create_contingency_journal_entry(self):
        Move = self.env['account.move'].with_context(show_parent_account=True)

        for rec in self:
            if rec.type == 'contingency':
                journal = self.env['account.journal'].search([
                    ('is_contingency', '=', True)
                ], limit=1)

                account_field = 'is_contingency'
                journal_error = _("Please configure a Contingency Journal.")
                account_error = _("No Contingency account found.")

            elif rec.type == 'emergency':
                journal = self.env['account.journal'].search([
                    ('is_emergency', '=', True)
                ], limit=1)

                account_field = 'is_emergency'
                journal_error = _("Please configure an Emergency Journal.")
                account_error = _("No Emergency account found.")

            else:
                continue

            if not journal:
                raise ValidationError(journal_error)

            line_vals = []
            total_amount = 0.0

            # ---------------------------------------------------------------------
            # Debit Budget Accounts
            # ---------------------------------------------------------------------
            for line in rec.contingency_to_ids:
                amount = line.additional_budget_granted or 0.0
                if not amount:
                    continue

                total_amount += amount

                line_vals.append((0, 0, {
                    'name': rec.name,
                    'account_id': line.account_id.id,
                    'debit': amount,
                    'credit': 0.0,
                }))

            if not total_amount:
                continue

            
            if rec.type == 'emergency' and total_amount > rec.emergency_balance:
                raise ValidationError(_(
                    "The Total Emergency Advance amount (%.2f) cannot exceed the available Emergency Balance (%.2f)."
                ) % (total_amount, rec.emergency_balance))

            
            source_line = rec.contingency_from_ids.filtered(
                lambda l: l.account_id and getattr(l.account_id, account_field, False)
            )[:1]

            if not source_line:
                raise ValidationError(account_error)

            today = fields.Date.to_date(fields.Date.context_today(self))
            move_date = today.replace(year=rec.fiscal_year_id.date_from.year)

            # Credit Source Account
            line_vals.append((0, 0, {
                'name': rec.name,
                'account_id': source_line.account_id.id,
                'debit': 0.0,
                'credit': total_amount,
            }))

            # ---------------------------------------------------------------------
            # Create Journal Entry
            # ---------------------------------------------------------------------
            move = Move.create({
                'journal_id': journal.id,
                'date': move_date,
                'ref': rec.name,
                'contingency_bill_fetched': True,
                'contingency_id': rec.id,
                'segment1': source_line.segment1.id,
                'segment2': source_line.segment2.id,
                'segment3': source_line.segment3.id,
                'segment4': source_line.segment4.id,
                'segment5': source_line.segment5.id,
                'segment6': source_line.segment6.id,
                'segment7': source_line.segment7.id,
                'segment8': source_line.segment8.id,
                'segment9': source_line.segment9.id,
                'segment10': source_line.segment10.id,
                'line_ids': line_vals,
            })

            move.action_post()
         # ---------------------------------------------------------------------
        # Update/Create Budget Lines (Emergency Only)
        # ---------------------------------------------------------------------
        if rec.type == 'emergency':
            Budget = self.env['budget.budget']
            BudgetLine = self.env['budget.lines'].with_context(
                show_parent_account=True
            )

            budget = Budget.search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id)
            ], limit=1)

            if not budget:
                raise ValidationError(
                    _("No Budget found for Fiscal Year %s.") % rec.fiscal_year_id.display_name
                )

            for line in rec.contingency_to_ids:
                if not line.additional_budget_granted:
                    continue

                budget_line = BudgetLine.search([
                    ('budget_id', '=', budget.id),
                    ('account_id', '=', line.account_id.id),
                    ('date_from','=', budget.date_from),
                    ('date_to','=', budget.date_to),
                    ('account_chapter_id','=', line.account_id.account_chapter_id.id),
                    ('account_sub_chapter_id','=', line.account_id.chapter_group_id.id),
                    ('segment1', '=', line.segment1.id),
                    ('segment2', '=', line.segment2.id),
                    ('segment3', '=', line.segment3.id),
                    ('segment4', '=', line.segment4.id),
                    ('segment5', '=', line.segment5.id),
                    ('segment6', '=', line.segment6.id),
                    ('segment7', '=', line.segment7.id),
                    ('segment8', '=', line.segment8.id),
                    ('segment9', '=', line.segment9.id),
                    ('segment10', '=', line.segment10.id),
                ], limit=1)

                if budget_line:
                    budget_line.planned_amount += line.additional_budget_granted
                else:
                    BudgetLine.create({
                        'budget_id': budget.id,
                        'account_id': line.account_id.id,
                        'planned_amount': line.additional_budget_granted,
                        'date_from': budget.date_from,
                        'date_to': budget.date_to,
                        'account_chapter_id': line.account_id.account_chapter_id.id,
                        'account_sub_chapter_id': line.account_id.chapter_group_id.id,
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
                    })

    def action_fetch_from_bills(self):
        self.ensure_one()

        segment = self.segment1

        moves = self.env['account.move'].search([
            ('move_type', '=', 'in_invoice'),
            ('state', 'in', ('approved','posted')),
            ('invoice_date', '>=', self.fiscal_year_id.date_from),
            ('invoice_date', '<=', self.fiscal_year_id.date_to),
            ('bill_type_id.bill_type', '=', 'disaster_bill'),
            # ('contingency_bill_fetched', '=', False),
            '|',
            ('segment1', 'child_of', segment.id),
            ('segment1', 'parent_of', segment.id),
        ])

        if not moves:
            raise ValidationError(_(
                "No approved and posted Disaster Bills were found for Fiscal Year '%s'."
            ) % self.fiscal_year_id.display_name)

        vals_list = []
        processed_moves = self.env['account.move']

        # Bill lines already fetched in this record
        existing_bill_line_ids = self.env['budget.contingency.to.line'].search([
            ('contingency_id', '=', self.id)
        ]).mapped('bill_line_id').ids

        for move in moves:
            has_new_line = False

            for line in move.invoice_line_ids.filtered(
                lambda l: l.account_id and l.id not in existing_bill_line_ids
            ):
                has_new_line = True

                vals_list.append((0, 0, {
                    'bill_id': move.id,
                    'bill_line_id': line.id,
                    'segment1': move.segment1.id,
                    'segment2': move.segment2.id,
                    'segment3': move.segment3.id,
                    'segment4': move.segment4.id,
                    'segment5': move.segment5.id,
                    'segment6': move.segment6.id,
                    'segment7': move.segment7.id,
                    'segment8': move.segment8.id,
                    'segment9': move.segment9.id,
                    'segment10': move.segment10.id,
                    'account_id': line.real_account_id.id,
                    'required_additional_budget': line.price_subtotal,
                }))

            if has_new_line:
                processed_moves |= move

        # Only create new records if any new bill lines exist
        if vals_list:
            self.write({
                'contingency_to_ids': vals_list,
            })

            # processed_moves.write({
            #     'contingency_bill_fetched': True,
            # })

    @api.depends('fiscal_year_id')
    def _compute_emergency_balance(self):
        FundLine = self.env['budget.fund.line']
    
        for rec in self:
            rec.emergency_balance = 0.0  
            if not rec.fiscal_year_id:
                continue
    
            emergency_lines = FundLine.search([
                ('fund_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('fund_type', '=', 'emergency'),
            ])
      
            rec.emergency_balance = sum(emergency_lines.mapped('balance'))
              

class BudgetContingencyFromLine(models.Model):
    _name = 'budget.contingency.from.line'
    _description = 'Budget Contingency From Line'

    contingency_id = fields.Many2one(
        'budget.contingency',
        required=True,
        ondelete='cascade',
    )

    segment1 = fields.Many2one('account.analytic.account', domain=[('is_mof', '=', True)])
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    budget_distribution_id = fields.Many2one(
        'budget.distribution.line',
        string='Budget Line',
    )

    approved_budget = fields.Monetary(
        currency_field='currency_id'
    )

    budget_used = fields.Monetary(
        currency_field='currency_id'
    )

    budget_balance = fields.Monetary( compute='_compute_budget_balance',
        currency_field='currency_id'
    )

    advance_amount_requested = fields.Monetary(
        currency_field='currency_id',
        compute='_compute_advance_amount_requested',
        store=True,
    )

    advance_amount_granted = fields.Monetary(
        currency_field='currency_id'
    )

    balance_on_request = fields.Monetary(
        currency_field='currency_id',compute='_compute_balance_on_request',store=True
    )

    currency_id = fields.Many2one(
        related='contingency_id.currency_id',
        store=True,
    )
    account_id = fields.Many2one(
        'account.account',
        context={'show_parent_account': True},
    )
    account_domain = fields.Char(
        compute="_compute_account_domain",
        
    )
    @api.depends(
        'contingency_id.contingency_to_ids.required_additional_budget',
    )
    def _compute_advance_amount_requested(self):
        for rec in self:
            rec.advance_amount_requested = sum(
                rec.contingency_id.contingency_to_ids.mapped(
                    'required_additional_budget'
                )
            )
    @api.constrains('advance_amount_granted', 'budget_balance',
                    'advance_amount_requested')
    def _check_advance_amount_granted(self):
        for rec in self:
            granted = rec.advance_amount_granted or 0.0
            rounding = rec.currency_id.rounding or 0.01
            if float_compare(granted, rec.budget_balance or 0.0,
                             precision_rounding=rounding) > 0:
                raise ValidationError(_(
                    "Advance Amount Granted (%(grant)s) cannot be greater than "
                    "the Budget Balance (%(bal)s).",
                    grant=f"{granted:,.2f}",
                    bal=f"{(rec.budget_balance or 0.0):,.2f}",
                ))
            if float_compare(granted, rec.advance_amount_requested or 0.0,
                             precision_rounding=rounding) > 0:
                raise ValidationError(_(
                    "Advance Amount Granted (%(grant)s) cannot be greater than "
                    "the Advance Amount Requested (%(req)s).",
                    grant=f"{granted:,.2f}",
                    req=f"{(rec.advance_amount_requested or 0.0):,.2f}",
                ))
    
    @api.depends('contingency_id.type')
    def _compute_account_domain(self):
        for rec in self:
            if rec.contingency_id.type == 'contingency':
                rec.account_domain = "[('is_contingency', '=', True)]"
            elif rec.contingency_id.type == 'emergency':
                rec.account_domain = "[('is_emergency', '=', True)]"
            else:
                rec.account_domain = "[]"
    
    
    @api.onchange('account_id', 'contingency_id.fiscal_year_id')
    def _onchange_account_id(self):
        self.approved_budget = 0.0
    
        if not self.account_id or not self.contingency_id.fiscal_year_id:
            return
    
        lines = self.env['budget.fund.line'].search([
            ('fund_id.fiscal_year_id', '=', self.contingency_id.fiscal_year_id.id),
            ('fund_type', '=', 'contingency'),
            ('account_id', '=', self.account_id.id),
        ])
    
        self.approved_budget = sum(lines.mapped('balance'))

    @api.depends('approved_budget', 'budget_used')
    def _compute_budget_balance(self):
        for rec in self:
            rec.budget_balance = abs(rec.approved_budget - rec.budget_used)

    @api.depends('advance_amount_requested', 'advance_amount_granted')
    def _compute_balance_on_request(self):
        for rec in self:
            rec.balance_on_request = (
                (rec.advance_amount_requested or 0.0)
                - (rec.advance_amount_granted or 0.0)
            )
            
    

class BudgetContingencyToLine(models.Model):
    _name = 'budget.contingency.to.line'
    _description = 'Budget Contingency To Line'

    contingency_id = fields.Many2one(
        'budget.contingency',
        required=True,
        ondelete='cascade',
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

    budget_distribution_id = fields.Many2one(
        'budget.distribution.line',
        string='Budget Line',
    )

    distributed_budget = fields.Monetary(
        currency_field='currency_id'
    )

    allocated_budget = fields.Monetary(
        currency_field='currency_id'
    )

    budget_balance = fields.Monetary(
        currency_field='currency_id', compute='_compute_budget_balance'
    )

    required_additional_budget = fields.Monetary(
        currency_field='currency_id'
    )

    additional_budget_granted = fields.Monetary(
        currency_field='currency_id',compute='_compute_additional_budget_granted',store=True)

    revised_distributed_budget = fields.Monetary(
        compute='_compute_revised_budget',
        store=True,
        currency_field='currency_id',
    )

    currency_id = fields.Many2one(
        related='contingency_id.currency_id',
        store=True,
    )
    account_id = fields.Many2one(
        'account.account',
        context={'show_parent_account': True},
    )

    bill_id = fields.Many2one('account.move',string="Bill")
    bill_line_id = fields.Many2one('account.move.line',string="Bill Line")

    # @api.constrains('required_additional_budget', 'budget_balance')
    # def _check_required_vs_balance(self):
    #     for line in self:
    #         if line.contingency_id.type != 'contingency':
    #             continue
    #         rounding = line.currency_id.rounding or 0.01
    #         if float_compare(line.required_additional_budget or 0.0,
    #                          line.budget_balance or 0.0,
    #                          precision_rounding=rounding) > 0:
    #             raise ValidationError(_(
    #                 "Additional Amount Requested (%(req)s) cannot be greater than "
    #                 "the Budget Balance (%(bal)s).",
    #                 req=f"{line.required_additional_budget:,.2f}",
    #                 bal=f"{line.budget_balance:,.2f}",
    #             ))

    # @api.onchange('required_additional_budget')
    # def _onchange_required_additional_budget(self):
    #     for line in self:
    #         if line.contingency_id.type != 'contingency':
    #             continue
    #         if (line.required_additional_budget or 0.0) > (line.budget_balance or 0.0):
    #             raise ValidationError(_(
    #                 "Additional Amount Requested (%(req)s) cannot exceed the Budget "
    #                 "Balance (%(bal)s).",
    #                 req=f"{line.required_additional_budget:,.2f}",
    #                 bal=f"{(line.budget_balance or 0.0):,.2f}",
    #             ))

    @api.depends('distributed_budget', 'allocated_budget')
    def _compute_budget_balance(self):
        for rec in self:
            rec.budget_balance = abs(rec.allocated_budget - rec.distributed_budget)

    @api.depends('distributed_budget', 'additional_budget_granted')
    def _compute_revised_budget(self):
        for rec in self:
            rec.revised_distributed_budget = (
                rec.distributed_budget +
                rec.additional_budget_granted
            )
            
            
    # @api.depends(
    # 'required_additional_budget',
    # 'contingency_id.contingency_to_ids.required_additional_budget',
    # 'contingency_id.contingency_from_ids.advance_amount_granted',
    # )
    # def _compute_additional_budget_granted(self):
    #     for rec in self:
    #         total_required = sum(
    #             rec.contingency_id.contingency_to_ids.mapped(
    #                 'required_additional_budget'
    #             )
    #         )
            
    
    #         total_granted = sum(
    #             rec.contingency_id.contingency_from_ids.filtered(
    #                 lambda l: l.account_id and l.account_id.is_contingency
    #             ).mapped('advance_amount_granted')
    #         )
            
            
    
    #         if total_required:
    #             rec.additional_budget_granted = (
    #                 total_granted
    #                 * rec.required_additional_budget
    #                 / total_required
    #             )
                
    #         else:
    #             rec.additional_budget_granted = 0.0


    @api.depends(
    'required_additional_budget',
    'contingency_id.type',
    'contingency_id.contingency_to_ids.required_additional_budget',
    'contingency_id.contingency_from_ids.advance_amount_granted',
    )
    def _compute_additional_budget_granted(self):
        for rec in self:
            total_required = sum(
                rec.contingency_id.contingency_to_ids.mapped(
                    'required_additional_budget'
                )
            )

            if rec.contingency_id.type == 'contingency':
                account_field = 'is_contingency'
            elif rec.contingency_id.type == 'emergency':
                account_field = 'is_emergency'
            else:
                account_field = False

            total_granted = sum(
                rec.contingency_id.contingency_from_ids.filtered(
                    lambda l: l.account_id and account_field and getattr(l.account_id, account_field, False)
                ).mapped('advance_amount_granted')
            )

            if total_required:
                rec.additional_budget_granted = (
                    total_granted * rec.required_additional_budget / total_required
                )
            else:
                rec.additional_budget_granted = 0.0
                
                