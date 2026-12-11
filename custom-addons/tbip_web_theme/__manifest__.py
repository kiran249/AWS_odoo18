# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Odoo Backend Theme",
    "version": "18.0.1.2.5",
    "summary": "This module offers a custom design for Odoo community edition.",
    "description": """ This module offers a custom design for Odoo community edition and also enables mobile view compatibility.
    Furthermore, it allows users to define design preferences.
    """,
    "category": "Themes/Backend",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_web_chatter",
        "tbip_web_dialog",
        "tbip_web_appsbar",
        "tbip_web_colors",
    ],
    "data": [
        "templates/web_layout.xml",
        "views/res_config_settings.xml",
    ],
    "assets": {
        "web._assets_primary_variables": [
            (
                "after",
                "web/static/src/scss/primary_variables.scss",
                "tbip_web_theme/static/src/scss/colors.scss",
            ),
            (
                "after",
                "web/static/src/scss/primary_variables.scss",
                "tbip_web_theme/static/src/scss/variables.scss",
            ),
        ],
        "web.assets_backend": [
            "tbip_web_theme/static/src/webclient/**/*.xml",
            "tbip_web_theme/static/src/webclient/**/*.scss",
            "tbip_web_theme/static/src/webclient/**/*.js",
            "tbip_web_theme/static/src/views/**/*.scss",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
    "post_init_hook": "_setup_module",
    "uninstall_hook": "_uninstall_cleanup",
}
