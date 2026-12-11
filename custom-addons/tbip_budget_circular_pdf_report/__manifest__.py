{
    "name": "ImpactPRO Budget Circular PDF Report",
    "version": "18.0.0.9",
    "category": "Accounting",
    "summary": "Budget Circular PDF Report",
    "description": """
        This module extends the Budget Control Module and presents a PDF Report for Budget Circular.
        Supports dynamic placeholders inside the General Instructions HTML field.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_budget_control", "tbip_one2many_searchable", "tbip_master_pdf_templates"],
    "data": [
        "report/budget_circular_pdf_report.xml",
        "report/report.xml",
        "views/budget_circular_views.xml",
        "views/budget_circular_annex_columns.xml",
        'data/tier_validation_exception_data.xml',

    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_circular_pdf_report/static/src/js/circular_print_current_view.js",
        ],
    },
    "images": "tbip_budget_circular_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
