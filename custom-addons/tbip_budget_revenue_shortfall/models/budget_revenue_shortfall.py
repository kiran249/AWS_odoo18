import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
from dateutil.relativedelta import relativedelta



class BudgetRevenueShortfall(models.Model):
    _name = 'budget.revenue.shortfall'
    _description = 'Budget Revenue Shortfall'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _('New'),
        tracking=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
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
    line_ids = fields.One2many(
        'revenue.shortfall.lines',
        'shortfall_id',
        string='Revenue Shortfall Lines',
        copy=True,
    )
    expenditure_line_ids = fields.One2many(
        'expenditure.adjustment.lines',
        'shortfall_id',
        string='Adjusted Expenditure Budget Lines',
        copy=True,
    )


    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Status',
        default='draft',
        copy=False,
        tracking=True,
    )
    finance_line_ids = fields.One2many(
        'revenue.shortfall.finance.line',
        'shortfall_id',
        string='Finance Lines',
        copy=True,
    )
    total_amount_financed = fields.Monetary(
        string='Total Amount Financed',
        currency_field='currency_id',
        compute='_compute_total_amount_financed',
        store=True,
    )
    budget_content = fields.Html(
        string='Revenue Shortfall Statements',
        sanitize=False,
        translate=True,
    )
    model_name = fields.Char(string='Model Name', compute='_compute_model_name')

    total_final_projected_shortfall = fields.Monetary(
        string='Total Final Projected Shortfall',
        currency_field='currency_id',
        compute='_compute_revenue_totals',
        store=True,
    )
    total_projection_percentage = fields.Float(
        string='Total Revenue Projection (%)',
        compute='_compute_revenue_totals',
        store=True,
    )
    total_shortfall_percentage = fields.Float(
        string='Total Shortfall (%)',
        compute='_compute_revenue_totals',
        store=True,
    )
    total_proposed_expenditure_reduction = fields.Monetary(
        string='Total Proposed Expenditure Reduction',
        currency_field='currency_id',
        compute='_compute_expenditure_totals',
        store=True,
    )

    additional_budget_required = fields.Monetary(
        string='Additional Budget Required',
        currency_field='currency_id',
        compute='_compute_additional_budget_required',
        store=True,
    )

    contingency_to_recover = fields.Monetary(
        string='Contingency to recover',
        currency_field='currency_id',
        compute='_compute_contingency_to_recover',
        # store=True,
    )


    def _six_month_error(self):
        self.ensure_one()
        if self.env['ir.config_parameter'].sudo().get_param(
            'tbip_budget_control.enforce_revenue_shortfall_six_month'
        ) != 'True':
            return False
        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            return False
        cutoff = fy.date_from + relativedelta(months=6)
        if fields.Date.context_today(self) < cutoff:
            return _(
                "Revenue Shortfall can be created for fiscal year %(fy)s only from "
                "%(date)s (6 months after the fiscal year starts).",
                fy=fy.display_name,
                date=cutoff.strftime('%d/%m/%Y'),
            )
        return False

    @api.constrains('fiscal_year_id')
    def _check_fiscal_year_six_months(self):
        for rec in self:
            msg = rec._six_month_error()
            if msg:
                raise ValidationError(msg)


    @api.depends('fiscal_year_id', 'contingency_balance')
    def _compute_contingency_to_recover(self):
        BudgetPlanning = self.env['budget.planning']

        for rec in self:
            rec.contingency_to_recover = 0.0

            if not rec.fiscal_year_id:
                continue

            planning = BudgetPlanning.search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
            ], limit=1)

            if planning:
                rec.contingency_to_recover = abs(
                    planning.contingency_amount - rec.contingency_balance
                )
    total_finance_required = fields.Monetary(
        string='Total financing required',
        currency_field='currency_id',
        compute='_compute_total_finance_required',
        store=True,
    )

    from_undistributed_budget = fields.Monetary(
        string='From Undistributed Budget',
        currency_field='currency_id',
    )
    new_finance_required_through_supplimentory = fields.Monetary(
    string='Net Additional Financing Required',
    currency_field = 'currency_id',
    compute = '_compute_new_finance_required_through_supplimentory',
    store = True,
    )

    contingency_balance = fields.Monetary(
        string='Contigency Balance',
        currency_field = 'currency_id',
        compute='_compute_special_balances',
        store=False,
    )

    undistributed_pool = fields.Monetary(
        string='Un-distributed Budget',
        currency_field='currency_id',
        compute='_compute_special_balances',
        store=False,
    )

    @api.depends('fiscal_year_id')
    def _compute_special_balances(self):
        FundLine = self.env['budget.fund.line']
    
        for rec in self:
            rec.contingency_balance = 0.0
            rec.undistributed_pool = 0.0
    
            if not rec.fiscal_year_id:
                continue
    
            contingency_lines = FundLine.search([
                ('fund_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('fund_type', '=', 'contingency'),
            ])
    
            undistributed_lines = FundLine.search([
                ('fund_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('fund_type', '=', 'surrender'),
            ])
    
            rec.contingency_balance = sum(contingency_lines.mapped('balance'))
            rec.undistributed_pool = sum(undistributed_lines.mapped('balance'))

    @api.depends('name')
    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.revenue.shortfall'

    @api.depends('finance_line_ids.amt_current')
    def _compute_total_amount_financed(self):
        for rec in self:
            rec.total_amount_financed = sum(
                rec.finance_line_ids.mapped('amt_current')
            )

    def action_load_accounts(self):
        for record in self:

            all_parent_accounts = self.env['account.account'].with_context(
                show_parent_account=True
            ).sudo().search([])

            def collect_accounts(accounts):
                result = self.env['account.account'].with_context(
                    show_parent_account=True
                )
                for acc in accounts:
                    if acc.show_in_re:
                        result |= acc
                    else:
                        children = self.env['account.account'].with_context(
                            show_parent_account=True
                        ).sudo().search([
                            ('parent_id', '=', acc.id)
                        ])
                        if children:
                            result |= collect_accounts(children)
                return result

            accounts_to_load = collect_accounts(all_parent_accounts)
            accounts_to_load = accounts_to_load.sorted(
                key=lambda acc: acc.chapter_group_id.sequence or 0
            )

            budget_category = 'general_budget'
            budget_types = self.env['budget.type'].search(
                [('show_in', '=', budget_category)]
            ).sorted(key=lambda bt: bt.sequence or 0)

            allowed_ceiling_types = ('tax', 'non_tax', 'centrally_managed')
            budget_types = budget_types.filtered(
                lambda bt: any(
                    ct.type in allowed_ceiling_types
                    for ct in bt.budget_ceiling_type_ids
                )
            )

            lines = []
            for btype in budget_types:
                allowed_groups = btype.account_chapter_ids.ids
                filtered_accounts = accounts_to_load.filtered(
                    lambda acc: acc.account_chapter_id.id in allowed_groups
                )
                for acc in filtered_accounts:
                    lines.append((0, 0, {
                        'account_id': acc.id,
                        'account_chapter_id': acc.chapter_group_id.id,
                        'account_sub_chapter_id': acc.account_chapter_id.id,
                        'budget_type_id': btype.id,
                    }))

            record.finance_line_ids = [(5, 0, 0)] + lines

    @api.depends(
        'line_ids.final_projected_shortfall',
        'line_ids.annual_projection',
        'line_ids.distributed_budget',
    )
    def _compute_revenue_totals(self):
        for rec in self:
            rec.total_final_projected_shortfall = sum(
                rec.line_ids.mapped('final_projected_shortfall')
            )
            total_distributed = sum(rec.line_ids.mapped('distributed_budget'))
            total_projection = sum(rec.line_ids.mapped('annual_projection'))
            rec.total_projection_percentage = (
                (total_projection / total_distributed)
                if total_distributed else 0.0
            )
            rec.total_shortfall_percentage = 1.0 - rec.total_projection_percentage

    @api.depends('expenditure_line_ids.proposed_expenditure_reduction')
    def _compute_expenditure_totals(self):
        for rec in self:
            rec.total_proposed_expenditure_reduction = sum(
                rec.expenditure_line_ids.mapped('proposed_expenditure_reduction')
            )

    @api.depends(
        'total_final_projected_shortfall',
        'total_proposed_expenditure_reduction',
    )
    def _compute_additional_budget_required(self):
        for rec in self:
            rec.additional_budget_required = abs(
                    (rec.total_final_projected_shortfall or 0.0)
                    + (rec.total_proposed_expenditure_reduction or 0.0)
            )

    @api.depends(
        'additional_budget_required',
        'contingency_to_recover',
    )
    def _compute_total_finance_required(self):
        for rec in self:
            rec.total_finance_required = abs(
                    (rec.additional_budget_required or 0.0)
                    + (rec.contingency_to_recover or 0.0)
            )

    @api.depends(
        'total_finance_required',
        'from_undistributed_budget',
    )
    def _compute_new_finance_required_through_supplimentory(self):
        for rec in self:
            rec.new_finance_required_through_supplimentory = abs(
                    (rec.total_finance_required or 0.0)
                    - (rec.from_undistributed_budget or 0.0)
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code(
                    'budget.revenue.shortfall'
                )
                vals['name'] = seq or _('New')
        return super().create(vals_list)

    @api.model
    def get_views(self, views, options=None):
        """Dynamically label / restrict segment columns based on the
        company's allowed analytic plans, mirroring the pattern used in
        tbip_distributed_budget.
        """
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


    def _get_commitment_for_expenditure_line(self, line):
        """Sum 'encum' of approved budget lines of this fiscal year matching
        the line's 10 segments and any account under its Sub Group."""
        self.ensure_one()
        if not self.fiscal_year_id or not line.account_chapter_id:
            return 0.0

        account_ids = self.env['account.account'].with_context(
            show_parent_account=True).sudo().search(
            [('account_chapter_id', '=', line.account_chapter_id.id)]).ids
        if not account_ids:
            return 0.0

        domain = [
            ('budget_id.fiscal_year_id', '=', self.fiscal_year_id.id),
            ('budget_id.state', '=', 'approved'),
            ('account_id', 'in', account_ids),
        ]
        for i in range(1, 11):
            f = 'segment%d' % i
            domain.append((f, '=', line[f].id or False))

        budget_lines = self.env['budget.lines'].with_context(
            show_parent_account=True).sudo().search(domain)
        return sum(budget_lines.mapped('encum'))

    def action_fetch_commitment_amount(self):
        self.ensure_one()
        if not self.expenditure_line_ids:
            raise ValidationError(_(
                "There are no expenditure lines. Fetch the expenditure lines first."
            ))

        matched = 0
        for line in self.expenditure_line_ids:
            amount = self._get_commitment_for_expenditure_line(line)
            if amount:
                matched += 1
            line.write({'commitment': amount})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Commitments updated"),
                'message': _("%(m)s of %(t)s line(s) have a commitment.",
                             m=matched, t=len(self.expenditure_line_ids)),
                'type': 'success',
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
    
    def action_fetch_from_distribution_t1_by_sub_group(self):
        """Same source as action_fetch_from_distribution_t1, but aggregates
        by sub_group_id: source lines sharing a sub_group are summed into
        one shortfall line. segment1, ceiling_type, account_id and
        distribution_t1_id are taken from the first source row seen in each
        sub-group; revised_distribution values are summed into distributed_budget;
        sub_group_id lands on account_chapter_id.
        """
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year first."))

        distributions = self.env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
        ])
        if not distributions:
            raise ValidationError(_(
                "No Budget Distribution T1 record found for fiscal year %s."
            ) % self.fiscal_year_id.display_name)

        source_lines = distributions.mapped('revenue_line_ids')
        if not source_lines:
            raise ValidationError(_(
                "The Budget Distribution T1 record(s) for %s contain no "
                "revenue lines."
            ) % self.fiscal_year_id.display_name)

        # Aggregate strictly by sub_group_id.
        groups = {}
        for src in source_lines:
            if not src.sub_group_id:
                continue
            key = src.sub_group_id.id
            if key not in groups:
                groups[key] = {
                    'amount': 0.0,
                    'segment1': src.segment1.id,
                    'ceiling': src.budget_ceiling_type_id.id,
                    'account': src.account_id.id,
                    'distribution': src.distribution_id.id,
                }
            groups[key]['amount'] += src.revised_distribution or 0.0

        if not groups:
            raise ValidationError(_(
                "No revenue lines with a Sub Group were found in Budget "
                "Distribution T1 for %s."
            ) % self.fiscal_year_id.display_name)

        self.line_ids.unlink()
        new_vals = [
            {
                'shortfall_id': self.id,
                'distribution_t1_id': data['distribution'],
                'segment1': data['segment1'],
                'budget_ceiling_type_id': data['ceiling'],
                'account_id': data['account'],
                'account_chapter_id': sub_group_id,
                'distributed_budget': data['amount'],
            }
            for sub_group_id, data in groups.items()
        ]
        self.env['revenue.shortfall.lines'].create(new_vals)

    def action_fetch_expenditure_from_distribution_t1_by_sub_group(self):
        """Same as action_fetch_from_distribution_t1_by_sub_group, but pulls
        from expenditure_line_ids and writes to expenditure_line_ids on this
        side. Source lines sharing a sub_group_id are summed into one
        adjustment line; segment1, ceiling_type, account_id and
        distribution_t1_id are taken from the first source row seen in each
        sub-group; revised_distribution values are summed into distributed_budget;
        sub_group_id lands on account_chapter_id.
        """
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please set a Fiscal Year first."))

        distributions = self.env['budget.distribution.t1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
        ])
        if not distributions:
            raise ValidationError(_(
                "No Budget Distribution T1 record found for fiscal year %s."
            ) % self.fiscal_year_id.display_name)

        source_lines = distributions.mapped('expenditure_line_ids')
        if not source_lines:
            raise ValidationError(_(
                "The Budget Distribution T1 record(s) for %s contain no "
                "expenditure lines."
            ) % self.fiscal_year_id.display_name)

        # Aggregate strictly by sub_group_id.
        groups = {}
        for src in source_lines:
            if not src.sub_group_id:
                continue
            key = src.sub_group_id.id
            if key not in groups:
                groups[key] = {
                    'amount': 0.0,
                    'segment1': src.segment1.id,
                    'ceiling': src.budget_ceiling_type_id.id,
                    'account': src.account_id.id,
                    'distribution': src.distribution_id.id,
                }
            groups[key]['amount'] += src.revised_distribution or 0.0

        if not groups:
            raise ValidationError(_(
                "No expenditure lines with a Sub Group were found in Budget "
                "Distribution T1 for %s."
            ) % self.fiscal_year_id.display_name)

        self.expenditure_line_ids.unlink()
        new_vals = [
            {
                'shortfall_id': self.id,
                'distribution_t1_id': data['distribution'],
                'segment1': data['segment1'],
                'budget_ceiling_type_id': data['ceiling'],
                'account_id': data['account'],
                'account_chapter_id': sub_group_id,
                'distributed_budget': data['amount'],
            }
            for sub_group_id, data in groups.items()
        ]
        self.env['expenditure.adjustment.lines'].create(new_vals)


            # till here



class RevenueShortfallLines(models.Model):
    _name = 'revenue.shortfall.lines'
    _description = 'Revenue Shortfall Line'

    shortfall_id = fields.Many2one(
        'budget.revenue.shortfall',
        string='Revenue Shortfall',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='shortfall_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='shortfall_id.currency_id',
        store=True,
        readonly=True,
    )

    # Segments (account.analytic.account) - shown / hidden dynamically via get_views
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

    distributed_budget = fields.Monetary(
        string='Distributed Budget',
        currency_field='currency_id',
    )
    performance_amount = fields.Monetary(
        string='Performance (6 months)',
        currency_field='currency_id',
    )
    annual_projection = fields.Monetary(
        string='Annual Projection (12 months)',
        currency_field='currency_id',
    )
    projected_annual_perf = fields.Float(
        string='Projected Annual Perf (%)',
        compute='_compute_projected_values',
        store=True,

    )
    projected_shortfall_amount = fields.Monetary(
        string='Projected Shortfall (Value)',
        currency_field='currency_id',
        compute='_compute_projected_values',
        store=True,

    )
    projected_shortfall_percent = fields.Float(
        string='Projected Shortfall (%)',
        compute='_compute_projected_values',
        store=True,
    )
    possible_new_sources = fields.Monetary(
        string='Possible New Sources (if short-fall ie more than 5%)',
        currency_field='currency_id',
    )
    final_projected_shortfall = fields.Monetary(
        string='Final Projected Shortfall',
        currency_field='currency_id',
        compute='_compute_final_values',
        store=True,

    )
    revised_revenue_budget = fields.Monetary(
        string='Revised Revenue Budget',
        currency_field='currency_id',
        compute='_compute_final_values',
        store=True,
    )

    account_chapter_id = fields.Many2one(
        comodel_name='account.chapter',
        string="Revenue Head",

    )

    distribution_t1_id = fields.Many2one(
        'budget.distribution.t1',
        string='Source Distribution',
        ondelete='set null',
    )

    @api.depends('distributed_budget', 'annual_projection')
    def _compute_projected_values(self):
        for line in self:
            approved = line.distributed_budget or 0.0
            projection = line.annual_projection or 0.0
            line.projected_shortfall_amount = projection - approved
            if approved:
                perf = projection / approved
            else:
                perf = 0.0
            line.projected_annual_perf = perf
            line.projected_shortfall_percent = (perf - 1.0) if approved else 0.0

    @api.depends(
        'projected_shortfall_amount',
        'possible_new_sources',
        'distributed_budget',
    )
    def _compute_final_values(self):
        for line in self:
            final = (line.projected_shortfall_amount or 0.0) + (
                    line.possible_new_sources or 0.0
            )
            line.final_projected_shortfall = abs(final)
            line.revised_revenue_budget = (line.distributed_budget or 0.0) + final


class ExpenditureAdjustmentLines(models.Model):
    _name = 'expenditure.adjustment.lines'
    _description = 'Adjusted Expenditure Budget Line'

    shortfall_id = fields.Many2one(
        'budget.revenue.shortfall',
        string='Revenue Shortfall',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='shortfall_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='shortfall_id.currency_id',
        store=True,
        readonly=True,
    )

    # Segments (account.analytic.account) - shown / hidden dynamically via get_views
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

    account_chapter_id = fields.Many2one(
        'account.chapter',
        string='Chapters',
    )

    # (a) Approved Budget - input
    distributed_budget = fields.Monetary(
        string='Revised Distributed Budget',
        currency_field='currency_id',
    )
    # (b) Distributed Budget - from IFMIS
    revised_distributed_budget = fields.Monetary(
        string='Distributed Budget',
        currency_field='currency_id',
    )
    # (c) Allocated Budget - manual input
    allocated_budget = fields.Monetary(
        string='Allocated Budget',
        currency_field='currency_id',
    )
 
    # (g) Balance (Unallocated) = f - c
    balance_unallocated = fields.Monetary(
        string='Balance (Unallocated)',
        currency_field='currency_id',
        compute='_compute_balance_unallocated',
        # store=True,
    )
    # (i) Adjustments for Shortfall (on budget balance) - constraint: i <= g
    proposed_expenditure_reduction = fields.Monetary(
        string='Proposed Expenditure Reduction',
        currency_field='currency_id',

    )
    distribution_t1_id = fields.Many2one(
        'budget.distribution.t1',
        string='Source Distribution',
        ondelete='set null',
    )

    commitment = fields.Monetary(
        string='Commitment',
        currency_field='currency_id',
    )

    @api.constrains('proposed_expenditure_reduction', 'balance_unallocated', 'commitment')
    def _check_proposed_expenditure_reduction(self):
        for line in self:
            if line.proposed_expenditure_reduction > (
                (line.balance_unallocated or 0.0) - (line.commitment or 0.0)
            ):
                raise ValidationError(_(
                    "Proposed Expenditure Reduction cannot exceed the available balance after deducting commitments."
                ))

    @api.depends('distributed_budget', 'allocated_budget')
    def _compute_balance_unallocated(self):
        for line in self:
            line.balance_unallocated = (
                    (line.distributed_budget or 0.0)
                    - (line.allocated_budget or 0.0)
            )


class RevenueShortfallFinanceLine(models.Model):
    _name = 'revenue.shortfall.finance.line'
    _description = 'Revenue Shortfall Finance Line'

    company_id = fields.Many2one(
        'res.company',
        related='shortfall_id.company_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='shortfall_id.currency_id',
        store=True,
        readonly=True,
    )
    shortfall_id = fields.Many2one(
        'budget.revenue.shortfall',
        string='Revenue Shortfall',
        required=True,
        ondelete='cascade',
        index=True,
    )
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
    budget_type_id = fields.Many2one('budget.type', string='Budget Type')
    account_chapter_domain = fields.Char(
        compute='_compute_account_chapter_domain', store=False
    )
    account_chapter_id = fields.Many2one(
        'account.chapter',
        string='Group',
        domain=lambda self: [
            ('id', 'in',
             self.env['account.chapter'].search([]).mapped('parent_id.id'))
        ],
    )
    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True},
    )
    account_sub_chapter_id = fields.Many2one('account.chapter', string='Sub Group')
    remarks = fields.Char(string='Remarks')

    amt_current = fields.Monetary(string='FY', currency_field='currency_id')
    label_current = fields.Char(compute='_compute_fy_labels', store=False)

    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)]
            rec.account_chapter_domain = json.dumps(domain)

    @api.depends('shortfall_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.shortfall_id.fiscal_year_id
            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year
            rec.label_current = f"Amount {year}" if year else "Amount FY"