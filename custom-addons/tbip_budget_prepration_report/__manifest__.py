# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Preparation Report",
    "version": "18.0.0.7",
    "summary": "Hierarchical report of Budget Preparations by Chart of "
               "Accounts, filterable by Budget Type and Organisation",
    "description": """

Generate reports using budget preprations (all states) with Account/Economic Segment and Organisation views for FY, FY+1, and FY+2.
    """,
    "category": "Accounting/Budget",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "OPL-1",
    "depends": [
        "account",               # account.account, account.fiscal.year
        "analytic",              # account.analytic.account (segment1)
        "tbip_account_parent",   # account.account.parent_id / 'view' type
        "tbip_budget_control", 
        "tbip_budget_statement_report",   # budget.preparation / l1 / l2
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/ir.model.access.csv",
        "views/budget_prepration_report_wizard_views.xml",
        "views/budget_prepration_report_menu.xml",
        "report/budget_prepration_pdf_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_prepration_report/static/src/scss/budget_prepration_report.scss",
            "tbip_budget_prepration_report/static/src/js/budget_prepration_report.js",
            "tbip_budget_prepration_report/static/src/xml/budget_prepration_report.xml",
        ],
    },
    'images': "tbip_budget_prepration_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
