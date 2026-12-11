{
    "name": "ImpactPRO Purchase Order and Contract PDF Report",
    "version": "18.0.0.1",
    "category": "Purchase",
    "summary": "Purchase order and contract printouts with editable PDF Templates",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_purchase_extension", "tbip_purchase_tier_validation", "tbip_advance_bill_creation", "tbip_master_pdf_templates"],
    "data": [
        "report/purchase_pdf_report.xml",
        "views/purchase_order_views.xml",
        "data/purchase_pdf_templates.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
