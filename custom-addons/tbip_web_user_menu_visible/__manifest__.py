# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Web User Full Name Menu Visible",
    "version": "18.0.0.2",
    "summary": "Display the Logged-in User's Full Name in the Top-Right Menu",
    "description": """
This module enhances the Odoo web interface by displaying the logged-in user's full name directly in the top-right user menu.

It removes the need to activate debug mode to identify the current user,
improving usability and accessibility for end users.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web"
    ],
    "images": [
        "tbip_web_user_menu_visible/static/description/icon.png"
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_web_user_menu_visible/static/src/xml/user_menu.xml",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
