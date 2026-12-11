{
    "name": "ImpactPRO Asset Sale PDF Report",
    "version": "18.0.0.0.3",
    "category": "Accounting/Accounting",
    "summary": "Dynamic PDF report for Asset Sale",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["tbip_asset_monetisation_sale", "tbip_master_pdf_templates"],
    "data": [
        "report/asset_monetisation_pdf_report.xml",
        "report/report.xml",
        "views/sale_order_views.xml",
    ],
    'images': 'tbip_asset_monetisation_pdf_report/static/description/icon.png',
    "installable": True,
    "application": False,
    "auto_install": False,
}
