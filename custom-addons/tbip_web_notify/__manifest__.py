# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Web Notify",
    "version": "18.0.1.1.1",
    "summary": "Send notification messages to users",
    "description": """ This module allows sending real-time
    notification messages to users in the web client.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web",
        "bus",
        "base",
        "mail",
    ],
    'images': "tbip_web_notify/static/description/icon.png",

    "assets": {
        "web.assets_backend": [
            "tbip_web_notify/static/src/js/services/*.js",
        ],
    },
    "demo": [
        "views/res_users_demo.xml",
    ],
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
