# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Odoo Theme AppsBar",
    "version": "18.0.1.1.5",
    "summary": "Adds a sidebar to the main screen",
    "description": """ This module adds a sidebar to the main screen.
    The sidebar displays a list of all installed apps,
    similar to the home menu, to ease navigation.
    """,
    "category": "Tools/UI",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "base_setup",
        "web",
    ],
    "data": [
        "templates/webclient.xml",
        "views/res_users.xml",
        "views/res_config_settings.xml",
    ],
    "assets": {
        "web._assets_primary_variables": [
            "tbip_web_appsbar/static/src/scss/variables.scss",
        ],
        "web._assets_backend_helpers": [
            "tbip_web_appsbar/static/src/scss/mixins.scss",
        ],
        "web.assets_web_dark": [
            (
                "after",
                "tbip_web_appsbar/static/src/scss/variables.scss",
                "tbip_web_appsbar/static/src/scss/variables.dark.scss",
            ),
        ],
        "web.assets_backend": [
            (
                "after",
                "web/static/src/webclient/webclient.js",
                "tbip_web_appsbar/static/src/webclient/webclient.js",
            ),
            (
                "after",
                "web/static/src/webclient/webclient.xml",
                "tbip_web_appsbar/static/src/webclient/webclient.xml",
            ),
            (
                "after",
                "web/static/src/webclient/webclient.js",
                "tbip_web_appsbar/static/src/webclient/menus/app_menu_service.js",
            ),
            (
                "after",
                "web/static/src/webclient/webclient.js",
                "tbip_web_appsbar/static/src/webclient/appsbar/appsbar.js",
            ),
            "tbip_web_appsbar/static/src/webclient/webclient.scss",
            "tbip_web_appsbar/static/src/webclient/appsbar/appsbar.xml",
            "tbip_web_appsbar/static/src/webclient/appsbar/appsbar.scss",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
    "post_init_hook": "_setup_module",
}
