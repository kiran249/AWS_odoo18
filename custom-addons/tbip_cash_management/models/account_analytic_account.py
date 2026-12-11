from odoo import fields, models

class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    is_debt = fields.Boolean(string='Is Debt', default=False, help="Indicates that this analytic account is used for debt-related transactions and cash planning.")

    # ── Annual Cash Plan Distribution Configurations ───────────────────────────
    # Revenue and expenditure: the Organisation's method is used on its
    # Annual Cash Plans for an account whose own setting, parent accounts,
    # Sub Group and Group set none
    # (see account.account._get_effective_acp_planning).
    acp_planning_method_expenditure = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
        ('commitment', 'Commitment-Based'),
    ], string='Expenditure Planning Method', tracking=True,
        help="Used on this Organisation's Expenditure Annual Cash Plans for "
             "accounts whose account (or parent accounts), Sub Group and Group "
             "set no method. If not set either, Equal Distribution.")
    acp_planning_trend_years_expenditure = fields.Integer(
        string='Trend Years (Expenditure)', default=1, tracking=True)
    acp_planning_growth_rate_expenditure = fields.Float(
        string='Growth Rate (Expenditure)', digits=(5, 4), tracking=True,
        help="Added to the previous years' average on Trend-Based lines. "
             "E.g. 10% plans 10% more than the average.")

    acp_planning_method_revenue = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
    ], string='Revenue Planning Method', tracking=True,
        help="Used on this Organisation's Revenue Annual Cash Plans for "
             "accounts whose account (or parent accounts), Sub Group and Group "
             "set no method. If not set either, Equal Distribution.")
    acp_planning_trend_years_revenue = fields.Integer(
        string='Trend Years (Revenue)', default=1, tracking=True)
    acp_planning_growth_rate_revenue = fields.Float(
        string='Growth Rate (Revenue)', digits=(5, 4), tracking=True,
        help="Added to the previous years' average on Trend-Based lines. "
             "E.g. 10% plans 10% more than the average.")

    acp_planning_method_debt = fields.Selection([
        ('manual', 'Manual'),
        ('auto_populate', 'Commitment Based'),
    ], string='Debt Planning Method', default='auto_populate', tracking=True)

    # ── Commitment Control Configurations ──────────────────────────────────────
    planning_method_salary_encumbrance = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
    ], string='Salary & Allowance Commitment Planning Method', default='equal_distribution',
       readonly=True, tracking=True,
       help="Salary & Allowance commitments are always planned by Equal Distribution.")

    creation_method_other_commitment = fields.Selection([
        ('pull_from_distribution', 'Pull from Approved Budget Distribution'),
        ('manual_entry', 'Manual Entry'),
    ], string='Other Commitment Creation Method', default='pull_from_distribution', tracking=True)

    planning_method_other_commitment = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('trend', 'Trend Analysis'),
    ], string='Other Commitment Planning Method', default='manual', tracking=True)
    trend_years_other_commitment = fields.Integer(
        string='Other Commitment Trend Years', tracking=True,
        help="Trend Analysis: how many previous fiscal years of actual expenditure "
             "give the monthly pattern (simple average). Empty: the value in Settings.")
    
    is_non_tsa = fields.Boolean(
        string='Non-TSA (Commercial Bank)',
        default=False,
        tracking=True,
        help="The province does not operate within the Treasury Single Account. "
             "It receives its approved cash limit by bank transfer from the TSA "
             "to its commercial bank account.",
    )

class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    salary_encumbrance_source_line_id = fields.Many2one(
        'other.commitment.line',   # was salary.commitment.plan.line
        string='Source Commitment Plan Line',
        index=True,
    )

    salary_encumbrance_fy_index = fields.Integer(
        string='FY Month Index (Salary/Allowance)',
        help="1-12, the fiscal-year-relative month this salary/allowance "
             "encumbrance covers. Used to tell locked (already-passed) "
             "months apart from upcoming ones when an Annual Cash Plan "
             "is revised.",
    )