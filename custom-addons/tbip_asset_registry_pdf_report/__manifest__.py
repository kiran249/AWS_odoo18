{
    "name": "ImpactPRO Asset Registry Report",
    "version": "18.0.0.1",
    "category": "Accounting/Accounting",
    "summary": "Dynamic HTML/PDF report for Fixed Assets driven by Master PDF Templates",
    "description": """
        Extends the Fixed Asset register (asset.asset) with an HTML Report page
        and a PDF report whose layout is taken from the selected Master PDF
        Template (tbip_master_pdf_templates).
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": ["web", "mail", "tbip_account_assets", "tbip_master_pdf_templates"],
    "data": [
        "report/asset_pdf_report.xml",
        "report/report.xml",
        "views/asset_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_asset_registry_pdf_report/static/src/js/asset_pdf_report_format.js",
        ],
    },
    "images": "tbip_asset_registry_pdf_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
