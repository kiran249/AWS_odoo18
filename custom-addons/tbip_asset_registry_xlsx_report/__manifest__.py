# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Asset Registry XLSX Report",
    "version": "18.0.0.2",
    "summary": "Filter-based Asset Registry report exported to Excel (XLSX)",
    "description": """
Asset Registry XLSX Report
==========================
Adds Asset Management > Reporting > Asset Registry Report.

A wizard (Organisation and Geolocation mandatory; Asset Status,
Classification and Category optional) searches the live Asset Registry
(asset.asset) and downloads an XLSX file. No PDF, no preview, no extra
screens: the wizard is the only reporting interface.

Data sources (no new fields on existing models):
    * tbip_account_assets            asset register, state, values, disposal
    * tbip_account_asset_acquisition acquisition method / type
    * tbip_asset_monetisation_sale   encumbrance (sale / lease / rental)
    """,
    "category": "Accounting/Accounting",
    "author": "Techno Brain Group",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "depends": [
        "tbip_account_assets",
        "tbip_account_asset_acquisition",
        "tbip_asset_monetisation_sale",
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/ir.model.access.csv",
        "views/asset_registry_report_wizard_views.xml",
        "views/asset_registry_report_menu.xml",
    ],
    "images": "tbip_asset_registry_xlsx_report/static/description/icon.png",
    "installable": True,
    "application": False,
    "auto_install": False,
}
