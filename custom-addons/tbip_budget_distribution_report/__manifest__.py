# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Distribution Report",
    "version": "18.0.0.7",
    "summary": "Hierarchical report of T1 -> T2 Budget Distributions by "
               "Chart of Accounts and Organisation",
    "description": """
Generate reports using budget distributions (all states, active only) with Account/Economic Segment and Organisation views for FY, FY+1, and FY+2.

    """,
    "category": "Accounting/Budget",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "OPL-1",
    "depends": [
        "account",                    # account.account, account.fiscal.year
        "analytic",                   # account.analytic.account (segment1)
        "tbip_account_parent",        # account.account.parent_id / coa_level
        "tbip_budget_distribution", 
        "tbip_budget_statement_report",  # budget.distribution.t1 + lines / menu
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/ir.model.access.csv",
        "views/budget_distribution_report_wizard_views.xml",
        "views/budget_distribution_report_menu.xml",
        "report/budget_distribution_pdf_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_distribution_report/static/src/scss/budget_distribution_report.scss",
            "tbip_budget_distribution_report/static/src/js/budget_distribution_report.js",
            "tbip_budget_distribution_report/static/src/xml/budget_distribution_report.xml",
        ],
    },
    "images": "tbip_budget_distribution_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
