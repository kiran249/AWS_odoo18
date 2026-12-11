{
    "name": "ImpactPRO Budget Instructions PDF Report",
    "version": "18.0.0.7",
    "category": "Accounting",
    "summary": "Budget Instructions PDF Report",
    "description": """
        This module extends the Budget Control Module and presents a PDF Report for Budget Instructions.
        Supports dynamic placeholders inside the General Instructions HTML field.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_budget_instructions", "tbip_master_pdf_templates"],
    "data": [
        "report/budget_instructions_pdf_report.xml",
        "report/report.xml",
        "views/budget_instructions_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_instructions_pdf_report/static/src/js/instructions_print_current_view.js",
        ],
    },
    "images": "tbip_budget_instructions_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}