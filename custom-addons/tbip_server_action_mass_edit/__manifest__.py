# -*- coding: utf-8 -*-
{
    "name": "ImpactPro Mass Editing",
    "version": "18.0.0.1",
    "summary": "Mass editing of records using server actions",
    "description": """ This module allows mass editing of records
    using configurable server actions, enabling
    efficient bulk updates.
    """,
    "category": "Tools",
    "author": "Techno Brain Group.",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "base",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/ir_actions_server.xml",
        "wizard/mass_editing_wizard.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "/tbip_server_action_mass_edit/static/src/js/record.esm.js",
            "/tbip_server_action_mass_edit/static/src/js/static_list.esm.js",
        ],
    },
    'images': ['static/description/icon.png'],

    "demo": [
        "demo/mass_editing.xml",
    ],
    "external_dependencies": {
        "python": [
            "openupgradelib",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
    "pre_init_hook": "pre_init_hook",
}
