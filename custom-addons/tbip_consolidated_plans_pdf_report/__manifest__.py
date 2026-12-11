{
    "name": "ImpactPRO Consolidated Procurement Plan PDF Report",
    "version": "18.0.0.2",
    "category": "Purchases",
    "summary": "Dynamic PDF Report for Consolidated Procurement Plan",
    "description": """
        This module extends the Procurement Plan consolidated and presents a PDF Report.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "tbip_ifmis_procurement", "tbip_master_pdf_templates"],
    "data": [
        "report/procurement_plan_consolidated_pdf_report.xml",
        "report/report_consolidated.xml",
        "views/procurement_plan_consolidated_views.xml",
        "data/procurement_plan_consolidated_pdf_template.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}