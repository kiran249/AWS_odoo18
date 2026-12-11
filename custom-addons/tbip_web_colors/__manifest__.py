# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Odoo Theme Colors",
    "version": "18.0.1.0.7",
    "summary": "Customize your Odoo colors",
    "description": """ This module provides options to customize
    the Odoo theme colors.
    """,
    "category": "Tools/UI",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "base_setup",
        "web_editor",
    ],
    "data": [
        "templates/webclient.xml",
        "views/res_config_settings.xml",
    ],
    "assets": {
        "web._assets_primary_variables": [
            ("prepend", "tbip_web_colors/static/src/scss/colors.scss"),
            (
                "before",
                "tbip_web_colors/static/src/scss/colors.scss",
                "tbip_web_colors/static/src/scss/colors_light.scss",
            ),
        ],
        "web.assets_web_dark": [
            (
                "after",
                "tbip_web_colors/static/src/scss/colors.scss",
                "tbip_web_colors/static/src/scss/colors_dark.scss",
            ),
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
    "uninstall_hook": "_uninstall_cleanup",
}
