{
    "name": "ImpactPRO Consolidated Monthly Cash Plan PDF Report",
    "version": "18.0.0.1",
    "category": "Accounting",
    "summary": "Consolidated Monthly Cash PDF Report",
    "description": """
        This module extends the Cash Management Module and presents a PDF Report.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "base", "account", "tbip_cash_management"],
    "data": [
        "report/monthly_consolidated_cash_plan_report.xml",
        "report/report.xml",
        "views/monthly_consolidated_cash_plan_views.xml",
    ],
    "images": "tbip_monthly_consolidated_cash_plan_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
