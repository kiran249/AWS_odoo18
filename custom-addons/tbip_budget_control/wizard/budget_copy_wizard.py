from odoo import models, fields, api
from odoo.exceptions import UserError,ValidationError
from datetime import datetime,date
from collections import defaultdict
from dateutil.relativedelta import relativedelta


class BudgetCopyWizard(models.TransientModel):
    _name = 'budget.copy.wizard'
    _description = 'Copy Previous Budget Wizard'

    current_budget_id = fields.Many2one('budget.planning', required=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', required=True)
    available_fiscal_year_ids = fields.Many2many(
            'account.fiscal.year',
            compute='_compute_available_fiscal_years'
        )
        
        
    #domain for previous fiscal year 
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
    
        current_budget_id = self.env.context.get('active_id')
        current_budget = self.env['budget.planning'].browse(current_budget_id)
    
        fiscal_years = []
    
        if current_budget and current_budget.fiscal_year_id:
            current_fy = current_budget.fiscal_year_id
    
            
            previous_fy = self.env['account.fiscal.year'].search([
                ('date_to', '<', current_fy.date_from)
            ], order='date_to desc', limit=1)
    
            if previous_fy:
                
                approved_budget = self.env['budget.planning'].search([
                    ('fiscal_year_id', '=', previous_fy.id),
                    ('state', '=', 'approved')
                ], limit=1)
    
                if approved_budget:
                    fiscal_years = [previous_fy.id]
    
        
        res['available_fiscal_year_ids'] = [(6, 0, fiscal_years)]
    
        
        res['fiscal_year_id'] = False
    
        
        res['current_budget_id'] = current_budget_id
    
        return res


    
                    
                    
    def action_copy(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise UserError("Please select Fiscal Year.")

        current = self.current_budget_id
        
        # 🔍 Find previous budget automatically
        previous = self.env['budget.planning'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('id', '!=', current.id)
        ], limit=1)

        if not previous:
            raise UserError("No budget planning found for this fiscal year.")

        # ❗ Optional: prevent overwrite
        if current.planning_line_ids:
            current.planning_line_ids.unlink()

        # ✅ Copy lines
        lines_vals = []
        for line in previous.planning_line_ids:
            lines_vals.append((0, 0, {
                'seq': line.seq,
                'company_id': line.company_id.id,
                'currency_id': line.currency_id.id,
                'account_chapter_id': line.account_chapter_id.id,
                'account_sub_chapter_id': line.account_sub_chapter_id.id,
                'level': line.level,
                'amt_current': line.amt_plus_1,
                'amt_plus_1':line.amt_plus_2,
                'accounts_control': line.accounts_control,
                'has_children': line.has_children,
                'indent_name': line.indent_name,
                'account_id': line.account_id.id,
                'budget_type_id': line.budget_type_id.id,
            }))

        current.write({
            'planning_line_ids': lines_vals,
            'budget_content': previous.budget_content or False,
            
        })
        
        old_lines = previous.planning_line_ids.sorted(key=lambda l: l.seq)
        new_lines = current.planning_line_ids.sorted(key=lambda l: l.seq)
        
        line_map = dict(zip(old_lines.ids, new_lines))
        
        for old_line in old_lines:
            if old_line.parent_line_id:
                new_line = line_map.get(old_line.id)
                parent_new = line_map.get(old_line.parent_line_id.id)
        
                if new_line and parent_new:
                    new_line.parent_line_id = parent_new.id
        
        
        lines = current.planning_line_ids.sorted(
            key=lambda l: (
                l.level,
                l.account_chapter_id.sequence or 0,
                l.account_id.code or '',
                l.id
            )
        )
        
        for idx, line in enumerate(lines):
            line.seq = idx + 1
            
        for line in current.planning_line_ids:
            if line.level == 0 and not line.account_chapter_id and not line.account_sub_chapter_id:
                max_seq = max(current.planning_line_ids.mapped('seq'))
                line.seq = max_seq + 1


        fiscal_year = current.fiscal_year_id
        if not fiscal_year:
            raise UserError("Current planning has no fiscal year.")
        
       
        #FY -2 (amt_minus_2)
        target_year_minus_2 = fiscal_year.date_from.year - 2
        
        fy_minus_2 = self.env['account.fiscal.year'].search([
            ('date_to', '>=', date(target_year_minus_2, 1, 1)),
            ('date_to', '<=', date(target_year_minus_2, 12, 31)),
        ], limit=1)
        
        if not fy_minus_2:
            raise UserError(f"No Fiscal Year found for FY-2 ({target_year_minus_2}).")
        
        date_from = fy_minus_2.date_from
        date_to = fy_minus_2.date_to
        
        for line in current.planning_line_ids:
            if not line.account_id:
                line.amt_minus_2 = 0.0
                continue
        
            all_accounts = self.env['account.account'].with_context(
                date_from=date_from,
                date_to=date_to,
                state='posted',
                strict_range=True,
                show_parent_account=True
            ).search([
                ('id', 'child_of', line.account_id.id)
            ])
        
            total_balance = sum(
                all_accounts.filtered(lambda a: a.account_type != 'view').mapped('balance')
            )
        
            line.amt_minus_2 = total_balance
        
        
        
        # FY -1 (amt_minus_1)
        target_year_minus_1 = fiscal_year.date_to.year - 1
        
        prev_year = self.env['account.fiscal.year'].search([
            ('date_to', '>=', date(target_year_minus_1, 1, 1)),
            ('date_to', '<=', date(target_year_minus_1, 12, 31)),
        ], limit=1)
        
        if not prev_year:
            raise UserError(f"No Fiscal Year found for FY-1 ({target_year_minus_1}).")
        
        budgets = self.env['budget.budget'].search([
            ('fiscal_year_id', '=', prev_year.id),
        ])
        
        if not budgets:
            raise UserError(f"No Budgets found for FY-1 ({target_year_minus_1}).")
        
        dist_lines = budgets.mapped('budget_distribution_ids')
        
        for line in current.planning_line_ids:
            if not line.account_id:
                line.amt_minus_1 = 0.0
                continue
        
            all_accounts = self.env['account.account'].with_context(
                show_parent_account=True
            ).search([
                ('id', 'child_of', line.account_id.id),
                ('account_type', '!=', 'view')
            ])
        
            matched_lines = dist_lines.filtered(
                lambda d: d.account_id.id in all_accounts.ids
            )
        
            total_approved = sum(matched_lines.mapped('approved_amount'))
        
            line.amt_minus_1 = total_approved
        
        return {'type': 'ir.actions.act_window_close'}