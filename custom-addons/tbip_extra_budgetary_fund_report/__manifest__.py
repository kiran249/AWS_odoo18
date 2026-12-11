# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Extra Budgetary Fund Report",
    "version": "18.0.0.1",
    "summary": "Extra Budgetary Fund report from the State Budget Statement",
    "description": """
Extra Budgetary Fund (EBF) report generated from the State Budget Statement
(Generation of State Budget Statement): EBF revenue and expenditure per
Organisation and Account for FY-2 .. FY+2, with the Surplus / (Deficit).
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
        "wizard/ebf_report_wizard_views.xml",
        "views/ebf_report_menu.xml",
        "report/ebf_pdf_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_extra_budgetary_fund_report/static/src/scss/ebf_report.scss",
            "tbip_extra_budgetary_fund_report/static/src/js/ebf_report.js",
            "tbip_extra_budgetary_fund_report/static/src/xml/ebf_report.xml",
        ],
    },
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}