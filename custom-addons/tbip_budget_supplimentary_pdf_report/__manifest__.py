{
    "name": "ImpactPRO Budget Supplimentary PDF Report",
    "version": "18.0.0.7",
    "category": "Accounting",
    "summary": "Budget Supplimentary PDF Report",
    "description": """
        This module extends the Budget Supplimentary Module and presents a PDF Report for it.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "tbip_budget_supplimentary", "tbip_one2many_searchable", "tbip_master_pdf_templates"],
    "data": [
        "report/budget_supplimentary_pdf_report.xml",
        "report/report.xml",
        "views/budget_supplimentary_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_supplimentary_pdf_report/static/src/js/supplimentary_print_current_view.js",
        ],
    },
    "images": "tbip_budget_supplimentary_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
