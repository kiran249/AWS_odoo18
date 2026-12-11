# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Preparation Status Report",
    "version": "18.0.0.1",
    "summary": "Budget preparation status of each agency / budget unit, "
               "grouped by Organisation, with PDF and Excel",
    "description": """
Report on the budget preparation status of each agency / budget unit
vis-a-vis the tasks and defined target timelines.

* Always grouped by Organisation (no View Type)
* Columns: Preparation, Budget Year, Organization, Ceiling Type, Status
* Filters: Budget Year, Organisation (incl. child Organisations),
  Ceiling Type, Status
* Preview inside the wizard (Back / Print PDF / Export Excel)
    """,
    "category": "Accounting/Budget",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "OPL-1",
    "depends": [
        "account",                        # account.fiscal.year
        "analytic",                       # account.analytic.account (segment1)
        "tbip_budget_control",            # budget.preparation
        "tbip_budget_statement_report",   # Budget > Reporting menu
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/ir.model.access.csv",
        "views/budget_prepration_status_report_wizard_views.xml",
        "views/budget_prepration_status_report_menu.xml",
        "report/budget_prepration_status_pdf_report.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}