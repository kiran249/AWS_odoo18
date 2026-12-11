{
    "name": "ImpactPRO Budget Revenue Shortfall PDF Report",
    "version": "18.0.0.6",
    "category": "Accounting",
    "summary": "Budget Revenue Shortfall PDF Report",
    "description": """
        This module extends the Budget Revenue Shortfall Module and presents a PDF Report for it.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "tbip_budget_revenue_shortfall", "tbip_one2many_searchable", "tbip_master_pdf_templates"],
    "data": [
        "report/budget_revenue_shortfall_pdf_report.xml",
        "report/report.xml",
        "views/budget_revenue_shortfall_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_revenue_shortfall_pdf_report/static/src/js/revenue_shortfall_print_current_view.js",
        ],
    },
    "images": "tbip_budget_revenue_shortfall_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
