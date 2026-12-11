# Copyright 2025 Techno Brain Group (https://www.technobraingroup.com)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).
{
    "name": "ImpactPRO Developer Console",
    "version": "18.0.0.1",
    "category": "Development",
    "summary": "Simple readonly terminal to monitor SQL, RPC, Print & Errors",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "LGPL-3",
    "images": "/tbip_dev_console/static/description/icon.png",
    "depends": ["base", "web"],
    "data": [
        "security/dev_console_security.xml",
        "security/ir.model.access.csv",
        "views/dev_console_menu.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_dev_console/static/src/css/dev_console.css",
            "tbip_dev_console/static/src/js/dev_console_action.js",
            "tbip_dev_console/static/src/xml/dev_console_action.xml",
        ],
    },
    "installable": True,
    "application": True,
}