from odoo import fields, models


class BudgetCeilingType(models.Model):
    _name = "budget.ceiling.type"
    _description = "Budget Ceiling Type"
    _rec_name = "name"

    name = fields.Char(string="Name", required=True,translate=True)
    code = fields.Char(string="Code")
    type = fields.Selection(
        selection=[
            ("tax", "Tax"),
            ("non_tax", "Non-Tax"),
            ("technical_revenue", "Technical Revenue"),
            ("centrally_managed", "Centrally Managed Revenue"),
            ("recurrent_expenditure", "Recurrent Expenditure"),
            ("capital_expenditure", "Capital Expenditure"),
            ("technical_expenditure", "Technical Expenditure"),
            ("centrally_managed_expenses", "Centrally Managed Expenses"),
            ("extra_budgetary_funds", "Extra Budgetary Funds"),
            ("extra_budgetary_funds_revenue","EBF Revenue"),
            ("extra_budgetary_funds_expenditure","EBF Expenditure"),
        ],
        string="Ceiling Type",
        store=True,
    )
