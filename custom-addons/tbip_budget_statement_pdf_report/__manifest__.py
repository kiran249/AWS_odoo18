{
    "name": "ImpactPRO Budget Statement PDF Report",
    "version": "18.0.0.9",
    "category": "Accounting",
    "summary": "Budget Statement PDF Report",
    "description": """
        This module extends the Budget Statement Module and presents a PDF Report.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "base", "account", "tbip_budget_control", "tbip_master_pdf_templates"],
    "data": [
        "security/ir.model.access.csv",
        "views/budget_statement_views.xml",
        "report/budget_statement_pdf_report.xml",
        "report/report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_statement_pdf_report/static/src/js/statement_print_current_view.js",
        ],
    },
    "images": "tbip_budget_statement_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
