{
    "name": "ImpactPRO Budget Planning PDF Report",
    "version": "18.0.1.0",
    "category": "Accounting",
    "summary": "Budget Plan PDF Report",
    "description": """
        This module extends the Budget Planning Module and presents a PDF Report.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": [
        "web", "base", "account",
        "tbip_budget_control",
        "tbip_one2many_searchable",
        "tbip_master_pdf_templates",
    ],
    "data": [
        "report/budget_planning_pdf_report.xml",
        "report/report.xml",
        "views/budget_planning_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_planning_pdf_report/static/src/js/planning_print_current_view.js",
        ],
    },
    "images": "tbip_budget_planning_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
