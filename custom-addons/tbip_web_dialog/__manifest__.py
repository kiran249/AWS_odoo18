# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Odoo Dialog Extension",
    "version": "18.0.1.0.2",
    "summary": "This module adds an option to dialogs to expand them to full screen mode",
    "description": """ This module adds an option to dialogs to expand them
    to full screen mode. Each user can define the initial
    state of dialogs in their preferences.
    """,
    "category": "Tools/UI",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web",
    ],
    "data": [
        "views/res_users.xml",
    ],
    "assets": {
        "web.assets_backend": [
            (
                "after",
                "web/static/src/core/dialog/dialog.js",
                "/tbip_web_dialog/static/src/core/dialog/dialog.js",
            ),
            (
                "after",
                "web/static/src/core/dialog/dialog.scss",
                "/tbip_web_dialog/static/src/core/dialog/dialog.scss",
            ),
            (
                "after",
                "web/static/src/core/dialog/dialog.xml",
                "/tbip_web_dialog/static/src/core/dialog/dialog.xml",
            ),
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
