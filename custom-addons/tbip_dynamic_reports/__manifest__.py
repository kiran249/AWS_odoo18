# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Dynamic Accounting Reports",
    "version": "18.0.1.3.1",
    "summary": "Dynamic on-screen accounting reports: Executive Summary, Balance Sheet, "
               "Profit and Loss, Cash Flow, Tax Report, Trial Balance, General Ledger, "
               "Day/Bank/Cash Book, Journals Audit, Partner Ledger, Aged Receivable/Payable, "
               "Analytic Report, Tax Return, EC Sales List",
    "description": """ Dynamic financial reports: the report on screen with its filters
    at the top, accounts and partners that unfold into their journal items,
    drill-down, comparison, horizontal groups, saved views, and export to PDF,
    Excel and CSV.
    """,
    "category": "Accounting/Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_report_engine",
        "tbip_accounting_pdf_reports",
    ],
    'images': "tbip_dynamic_reports/static/description/icon.png",
    "data": [
        "security/ir.model.access.csv",
        "views/menu.xml",
        "views/horizontal_group_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "tbip_dynamic_reports/static/tests/tours/*.js",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
