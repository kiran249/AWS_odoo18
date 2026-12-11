{
    "name": "ImpactPRO Budget Plan PDF Report",
    "version": "18.0.0.8",
    "category": "Accounting",
    "summary": "Budget Plan PDF Report",
    "description": """
        This module extends the Budget Plan Module and presents a PDF Report for it.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_budget_plan", "tbip_master_pdf_templates"],
    "data": [
        	"report/budget_plan_pdf_report.xml",
        	"report/report.xml",
            "views/budget_plan_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_plan_pdf_report/static/src/js/budget_plan_report_format.js",
        ],
    },
    "images": "tbip_budget_plan_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}