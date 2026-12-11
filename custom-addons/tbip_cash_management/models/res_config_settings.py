from odoo import fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # ── Revenue ────────────────────────────────────────────────────────────────
    planning_method_revenue = fields.Selection([
        ('manual',             'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year',      'Trend-Based'),
    ], string='Revenue Planning Method',
       config_parameter='annual_cash_plan.planning_method_revenue',
       default='manual')

    planning_trend_years_revenue = fields.Integer(
        string='Trend Years (Revenue)',
        config_parameter='annual_cash_plan.planning_trend_years_revenue',
        default=1,
    )

    # ── Expenditure ────────────────────────────────────────────────────────────
    planning_method_expenditure = fields.Selection([
        ('manual',             'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year',      'Trend-Based'),
        ('commitment',         'Commitment-Based'),
    ], string='Expenditure Planning Method',
       config_parameter='annual_cash_plan.planning_method_expenditure',
       default='manual')

    planning_trend_years_expenditure = fields.Integer(
        string='Trend Years (Expenditure)',
        config_parameter='annual_cash_plan.planning_trend_years_expenditure',
        default=1,
    )

    # ── Debt ───────────────────────────────────────────────────────────────────
    planning_method_debt = fields.Selection([
        ('manual',      'Manual'),
        ('auto_populate',  'Auto-Populate'),
    ], string='Debt Planning Method',
       config_parameter='annual_cash_plan.planning_method_debt',
       default='manual')

    # ── Salary & Allowance Encumbrance Plan ──────────────────────────────
    planning_method_salary_encumbrance = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
    ], string='Salary & Allowance Commitment Planning Method',
       config_parameter='salary_allowance.planning_method_encumbrance',
       default='equal_distribution')


    
    # ── Other Expenditure Commitment Plan ────────────────────────────────
    planning_method_other_commitment = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('trend', 'Trend Analysis'),
    ], string='Other Commitment Planning Method',
       config_parameter='other_commitment.planning_method',
       default='manual')

    trend_years_other_commitment = fields.Integer(
        string='Other Commitment Trend Years',
        config_parameter='other_commitment.trend_years',
        default=3,
        help="Trend Analysis: how many previous fiscal years of actual expenditure "
             "give the monthly pattern, when the organisation sets none.")

    creation_method_other_commitment = fields.Selection([
        ('pull_from_distribution', 'Pull from Approved Budget Distribution'),
        ('manual_entry', 'Manual Entry'),
    ], string='Other Commitment Creation Method',
       config_parameter='other_commitment.creation_method',
       default='pull_from_distribution')