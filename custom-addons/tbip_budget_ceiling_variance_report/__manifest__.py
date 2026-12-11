# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Ceiling vs Estimate Variance Report",
    "version": "18.0.0.1",
    "summary": "Proposed ceiling vs. deviation of each Budget Preparation "
               "account per year, with preview, PDF and Excel",
    "description": """
Budget Ceiling vs Estimate Variance Report on budget.preparation.l1 (the account
lines of a Budget Preparation, form view_budget_preparation_l1_form_current).

* One line per account of the selected Budget Year, grouped by Organisation
* Columns: Organisation, Account, then Proposed Ceiling Amount,
  Total Deviation, Total and Variance, each with FY / FY+1 / FY+2
  sub-columns (same as the Budget Preparation form)
* Filters: Budget Year, Organisation (incl. child Organisations),
  Ceiling Type, Account
* Preview inside the wizard (Back / Print PDF / Export Excel)
    """,
    "category": "Accounting/Budget",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "OPL-1",
    "depends": [
        "account",                        # account.fiscal.year
        "analytic",                       # account.analytic.account (segment1)
        "tbip_budget_control",            # budget.preparation / .l1
        "tbip_budget_statement_report",   # Budget > Reporting menu
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/ir.model.access.csv",
        "views/budget_ceiling_variance_report_wizard_views.xml",
        "report/budget_ceiling_variance_pdf_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_ceiling_variance_report/static/src/js/ceiling_variance_monetary_format.js",
        ],
    },
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}