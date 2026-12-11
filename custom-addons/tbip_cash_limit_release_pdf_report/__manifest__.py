{
    "name": "ImpactPRO Cash Limit Release Plan PDF Report",
    "version": "18.0.0.2",
    "category": "Accounting",
    "summary": "Cash Limit Release PDF Report",
    "description": """
        This module extends the Cash Management Module and presents a PDF Report.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "base", "account", "tbip_cash_management"],
    "data": [
        "report/cash_limit_release_plan_report.xml",
        "report/report.xml",
        "views/cash_limit_release_plan_views.xml",
    ],
    "images": "tbip_cash_limit_release_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
