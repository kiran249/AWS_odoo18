# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Odoo Theme Chatter",
    "version": "18.0.1.2.5",
    "summary": "Adds options for the chatter",
    "description": """ This module improves the design of the chatter and
    adds a user preference to set the position of the chatter
    in the form view.
    """,
    "category": "Tools/UI",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "mail",
    ],
    "data": [
        "views/res_users.xml",
    ],
    "assets": {
        "web._assets_primary_variables": [
            (
                "after",
                "web/static/src/scss/primary_variables.scss",
                "tbip_web_chatter/static/src/scss/variables.scss",
            ),
        ],
        "web.assets_backend": [
            "tbip_web_chatter/static/src/core/**/*.*",
            "tbip_web_chatter/static/src/chatter/*.scss",
            "tbip_web_chatter/static/src/chatter/*.xml",
            (
                "after",
                "mail/static/src/chatter/web_portal/chatter.js",
                "tbip_web_chatter/static/src/chatter/chatter.js",
            ),
            (
                "after",
                "mail/static/src/chatter/web/form_compiler.js",
                "tbip_web_chatter/static/src/views/form/form_compiler.js",
            ),
            "tbip_web_chatter/static/src/views/form/form_renderer.js",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
