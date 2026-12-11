# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Expenditure Budget Report",
    "version": "18.0.0.1",
    "summary": "Expenditure Budget report from the State Budget Statement",
    "description": """
Expenditure Budget report generated from the State Budget Statement
(Generation of State Budget Statement): expenditure per Ceiling Type
(Recurrent, Centrally Managed, Technical, Capital), Organisation and Account
for FY-2 .. FY+2, with the Grand Total.
Interactive report page, PDF and XLSX.
    """,
    "category": "Accounting/Budget",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "depends": [
        "account",
        "analytic",
        "tbip_account_parent",
        "tbip_budget_control",
        "tbip_budget_statement_report",
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/ir.model.access.csv",
        "wizard/expenditure_budget_report_wizard_views.xml",
        "views/expenditure_budget_report_menu.xml",
        "report/expenditure_budget_pdf_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_expenditure_budget_report/static/src/scss/expenditure_budget_report.scss",
            "tbip_expenditure_budget_report/static/src/js/expenditure_budget_report.js",
            "tbip_expenditure_budget_report/static/src/xml/expenditure_budget_report.xml",
        ],
    },
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}