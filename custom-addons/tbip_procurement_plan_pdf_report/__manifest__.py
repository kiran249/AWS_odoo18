{
    "name": "ImpactPRO Procurement Plan PDF Report",
    "version": "18.0.0.2",
    "category": "Purchase",
    "summary": "Dynamic PDF Report for Annual Procurement Plan",
    "description": """
        This module extends the Annual Procurement Plan and presents a PDF Report.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "tbip_ifmis_procurement", "tbip_procurement_plan_tier_validation", "tbip_master_pdf_templates"],
    "data": [
        "report/annual_procurement_plan_report.xml",
        "report/report.xml",
        "report/procurement_plan_line_pdf_report.xml",
        "report/report_line.xml",
        "views/annual_procurement_plan_views.xml",
        "views/procurement_plan_line_views.xml",
        "data/procurement_plan_pdf_template.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}