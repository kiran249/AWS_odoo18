from odoo import fields, models

class AccountChapter(models.Model):
    _inherit = 'account.chapter'

    is_salary_allowance = fields.Boolean(
        string='Salary & Allowances',
        help='If checked, expenditure booked against accounts under this '
             'chapter (Group or Sub-Group level) will generate a salary/'
             'allowance encumbrance when the Annual Cash Plan is approved.',
    )
    is_other_expenditure = fields.Boolean(
        string='Other Expenditure',
        help='If checked, the accounts under this chapter (Group or Sub-Group '
             'level) get an Other Expenditure commitment plan, created and '
             'approved automatically when the Budget Distribution is approved, '
             'as for Salary & Allowances.',
    )

    # ── Annual Cash Plan Configuration ──────────────────────────────────────
    # Used when the account and its parent accounts set none: Sub Group,
    # then Group, then the plan's Organisation
    # (see account.account._get_effective_acp_planning).
    acp_planning_method_expenditure = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
        ('commitment', 'Commitment-Based'),
    ], string='Expenditure Planning Method',
        help="Used for the accounts in this Group / Sub Group that (with their "
             "parent accounts) set no method. Sub Group is checked before Group; "
             "if neither sets one, the plan's Organisation is used.")

    acp_planning_trend_years_expenditure = fields.Integer(
        string='Trend Years (Expenditure)', default=1
    )

    acp_planning_growth_rate_expenditure = fields.Float(
        string='Growth Rate (Expenditure)', digits=(5, 4),
        help="Added to the previous years' average on Trend-Based lines. "
             "E.g. 10% plans 10% more than the average.",
    )

    acp_planning_method_revenue = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
    ], string='Revenue Planning Method',
        help="Used for the accounts in this Group / Sub Group that (with their "
             "parent accounts) set no method. Sub Group is checked before Group; "
             "if neither sets one, the plan's Organisation is used.")

    acp_planning_trend_years_revenue = fields.Integer(
        string='Trend Years (Revenue)', default=1
    )

    acp_planning_growth_rate_revenue = fields.Float(
        string='Growth Rate (Revenue)', digits=(5, 4),
        help="Added to the previous years' average on Trend-Based lines. "
             "E.g. 10% plans 10% more than the average.",
    )
