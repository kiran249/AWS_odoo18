# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Web Environment Ribbon",
    "version": "18.0.1.0.1",
    "summary": "Display environment ribbon in the web interface",
    "description": """ This module displays a visual ribbon
    in the Odoo web interface to indicate the current environment (e.g. DEV, TEST, PROD).
    """,
    "category": "Web",
    "author": "Techno Brain Group.",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web",
    ],
    "data": [
        "data/ribbon_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_web_environment_ribbon/static/src/components/environment_ribbon/*",
        ],
    },
    'images': "tbip_web_environment_ribbon/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}