# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Dynamic Report Engine",
    "version": "18.0.1.1.0",
    "summary": "Engine for on-screen dynamic reports with filters, folding, drill-down, "
               "saved views and PDF, Excel and CSV export",
    "description": """ The screen, the filters, the table, the saved views and the
    PDF, Excel and CSV exports of the ImpactPRO dynamic reports. A report is a
    Python model declaring its columns, filters and options.
    """,
    "category": "Productivity",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web",
    ],
    "external_dependencies": {"python": ["xlsxwriter"]},
    'images': "tbip_report_engine/static/description/icon.png",
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "report/report_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_report_engine/static/src/report/*",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
