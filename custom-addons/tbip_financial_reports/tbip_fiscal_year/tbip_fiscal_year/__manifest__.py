# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Fiscal Year",
    "version": "18.0.0.2",
    "summary": "This module provides a feature for setting Fiscal Year & Lock Date.",
    "description": """ This module provides a feature for setting Fiscal Year & Lock Date.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": ["account", "mail"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "wizard/change_lock_date.xml",
        "views/fiscal_year.xml",
        "views/settings.xml",
    ],
    'images': "tbip_fiscal_year/static/description/icon.png",
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
