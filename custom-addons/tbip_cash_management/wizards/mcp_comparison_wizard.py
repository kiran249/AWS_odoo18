import json

from odoo import models, fields, api
import calendar
from dateutil.relativedelta import relativedelta

class McpComparisonWizard(models.TransientModel):
    _name = 'mcp.comparison.wizard'
    _description = 'Monthly Cash Plan Comparison Wizard'

    plan_id = fields.Many2one('monthly.cash.plan', string='Monthly Cash Plan')
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year')
    segment1 = fields.Many2one('account.analytic.account', string='Organization')
    
    line_ids = fields.One2many('mcp.comparison.wizard.line', 'wizard_id', string='Comparison Lines')
    
    company_id = fields.Many2one('res.company', related='plan_id.company_id')
    currency_id = fields.Many2one('res.currency', related='plan_id.currency_id')

    # The approved budget is the same for every month of an account, so it is
    # shown once for the plan in the header rather than on each row.
    prev_approved_budget = fields.Monetary(string='Prev Approved Budget', readonly=True)
    curr_approved_budget = fields.Monetary(string='Curr Approved Budget', readonly=True)

    prev_year_label = fields.Char(compute='_compute_year_labels', string="Prev Year Label")
    curr_year_label = fields.Char(compute='_compute_year_labels', string="Curr Year Label")
    # The two year labels as spanning headers over their own columns, read by
    # the multi_header_group widget on line_ids.
    year_groups_json = fields.Char(compute='_compute_year_labels', string="Year Header Groups")

    @api.depends('fiscal_year_id')
    def _compute_year_labels(self):
        for rec in self:
            if not rec.fiscal_year_id:
                rec.prev_year_label = "Previous Year"
                rec.curr_year_label = "Current Year"
                continue
                
            curr_year = rec.fiscal_year_id.date_from.year if rec.fiscal_year_id.date_from else ''
            
            prev_fy = self.env['account.fiscal.year'].search([
                ('company_id', '=', rec.company_id.id),
                ('date_to', '<', rec.fiscal_year_id.date_from)
            ], order='date_to desc', limit=1)
            
            prev_year = prev_fy.date_from.year if prev_fy and prev_fy.date_from else ''
            
            rec.prev_year_label = f"Previous Year ({prev_year})" if prev_year else "Previous Year"
            rec.curr_year_label = f"Current Year ({curr_year})" if curr_year else "Current Year"

        for rec in self:
            rec.year_groups_json = json.dumps([
                {
                    'label': rec.prev_year_label,
                    'columns': ['prev_planned_amount', 'prev_actual_amount',
                                'prev_plan_vs_actual'],
                    'color': '#17a2b8',
                },
                {
                    'label': rec.curr_year_label,
                    'columns': ['curr_plan'],
                    'color': '#28a745',
                },
            ])

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        plan_id = self.env.context.get('default_plan_id')
        if not plan_id:
            return res
            
        plan = self.env['monthly.cash.plan'].browse(plan_id)
        res['plan_id'] = plan.id
        res['fiscal_year_id'] = plan.fiscal_year_id.id
        res['segment1'] = plan.segment1.id
        res['curr_approved_budget'] = sum(plan.line_ids.mapped('approved_budget'))

        # Find previous Fiscal Year
        prev_fy = self.env['account.fiscal.year'].search([
            ('company_id', '=', plan.company_id.id),
            ('date_to', '<', plan.fiscal_year_id.date_from)
        ], order='date_to desc', limit=1)

        prev_mcp = False
        if prev_fy:
            prev_mcp = self.env['monthly.cash.plan'].search([
                ('fiscal_year_id', '=', prev_fy.id),
                ('month_selection', '=', plan.month_selection),
                ('segment1', '=', plan.segment1.id),
                ('plan_type', '=', plan.plan_type),
                ('state', '!=', 'cancelled')
            ], order='id desc', limit=1)

        res['prev_approved_budget'] = sum(prev_mcp.line_ids.mapped('approved_budget')) if prev_mcp else 0.0

        # Pre-fetch all previous lines mapped by key
        prev_lines_map = {}
        if prev_mcp:
            for pl in prev_mcp.line_ids:
                key = (
                    pl.account_id.id,
                    pl.segment1.id, pl.segment2.id, pl.segment3.id, pl.segment4.id, pl.segment5.id,
                    pl.segment6.id, pl.segment7.id, pl.segment8.id, pl.segment9.id, pl.segment10.id
                )
                prev_lines_map[key] = pl

        # Fetch analytic lines for previous FY for the specific month
        analytic_lines = self.env['account.analytic.line']
        AnnualPlan = self.env['annual.cash.plan']
        segment_field_map = AnnualPlan._get_segment_field_map()
        
        cal_month = int(plan.month_selection) if plan.month_selection else 1
        
        if prev_fy:
            prev_fy_start_month = prev_fy.date_from.month
            cal_year = (prev_fy.date_from.year if cal_month >= prev_fy_start_month else prev_fy.date_from.year + 1)
            prev_m_start = fields.Date.from_string(f"{cal_year}-{cal_month:02d}-01")
            prev_m_end = prev_m_start + relativedelta(months=1, days=-1)
            
            domain = [
                ('is_commitment', '=', True),
                ('amount', '>', 0),
                ('date', '>=', prev_m_start),
                ('date', '<=', prev_m_end),
                ('company_id', '=', plan.company_id.id),
            ]
            al_field = segment_field_map.get('segment1')
            if al_field and plan.segment1:
                domain.append((al_field, '=', plan.segment1.id))
            analytic_lines = self.env['account.analytic.line'].search(domain)

        account_cache = {}
        lines_to_create = []
        for line in plan.line_ids:
            if not line.account_id:
                continue

            key = (
                line.account_id.id,
                line.segment1.id, line.segment2.id, line.segment3.id, line.segment4.id, line.segment5.id,
                line.segment6.id, line.segment7.id, line.segment8.id, line.segment9.id, line.segment10.id
            )
            pl = prev_lines_map.get(key)

            # Filter analytic lines for this account and segments. A view
            # account takes the transactions of its posting accounts beneath it.
            account_ids = account_cache.setdefault(
                line.account_id.id, AnnualPlan._get_posting_account_ids(line.account_id))
            al_filtered = analytic_lines.filtered(lambda l: l.general_account_id.id in account_ids)
            for i in range(1, 11):
                seg = getattr(line, f'segment{i}')
                if seg:
                    al_fname = segment_field_map.get(f'segment{i}')
                    if al_fname:
                        al_filtered = al_filtered.filtered(lambda l: getattr(l, al_fname).id == seg.id)
                        
            month_name = calendar.month_name[cal_month]
            
            prev_planned = getattr(pl, 'planned_amount', 0.0) if pl else 0.0
            curr_planned = getattr(line, 'planned_amount', 0.0)

            # Previous Actual
            prev_actual = 0.0
            if prev_fy:
                m_lines = al_filtered.filtered(lambda l: prev_m_start <= l.date <= prev_m_end)
                prev_actual = sum(m_lines.mapped('amount'))
            
            lines_to_create.append((0, 0, {
                'sequence': line.sequence,
                'month_name': month_name,
                'account_id': line.account_id.id,
                'account_chapter_id': line.account_chapter_id.id,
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
                'prev_planned_amount': prev_planned,
                'prev_actual_amount': prev_actual,
                'prev_plan_vs_actual': prev_planned - prev_actual,
                'curr_plan': curr_planned,
            }))

        res['line_ids'] = lines_to_create
        return res

class McpComparisonWizardLine(models.TransientModel):
    _name = 'mcp.comparison.wizard.line'
    _description = 'Monthly Cash Plan Comparison Wizard Line'

    wizard_id = fields.Many2one('mcp.comparison.wizard', ondelete='cascade')
    sequence = fields.Integer(string='No.')
    month_name = fields.Char(string='Month')
    
    account_id = fields.Many2one('account.account', string='Account')
    account_chapter_id = fields.Many2one('account.chapter', string='Sub Group')
    segment1 = fields.Many2one('account.analytic.account', string='Organization')
    segment2 = fields.Many2one('account.analytic.account', string='CounterParty')
    segment3 = fields.Many2one('account.analytic.account', string='Program')
    segment4 = fields.Many2one('account.analytic.account', string='Geo-Location')
    segment5 = fields.Many2one('account.analytic.account', string='Source of Fund')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')
    
    prev_planned_amount = fields.Monetary(string='Prev Planned Amount')
    prev_actual_amount = fields.Monetary(string='Prev Actual Amount')
    prev_plan_vs_actual = fields.Monetary(string='Plan vs Actual')
    
    curr_plan = fields.Monetary(string='Curr Plan')
    
    currency_id = fields.Many2one('res.currency', related='wizard_id.currency_id')
