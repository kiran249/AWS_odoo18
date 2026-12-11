# Copyright (C) 2013 Therp BV (<http://therp.nl>).
# Copyright (C) 2022 XCG Consulting (<https://xcg-consulting.fr/>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "ImpactPRO Remove Odoo Bindings",
    "version": "18.0.0.3",
    "summary": "This Module removes links for odoo docs, website, My odoo account and disables AI Copywriter feature from HTML fields.",
    "description": "This Module removes links for odoo docs, website, My odoo account and disables AI Copywriter feature from HTML fields.",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "license": "AGPL-3",
    "category": "Tools",
    "depends": ["mail"],
    "data": ["views/ir_ui_menu.xml"],
    "assets": {
        "web.assets_backend": [
            "tbip_disable_odoo_online/static/src/js/user_menu_items.esm.js",
            'tbip_disable_odoo_online/static/src/js/disable_ai.js',
            'tbip_disable_odoo_online/static/src/css/disable_ai.css',
        ],
    },
    "images": "tbip_remove_login_links/static/description/icon.png",
    "installable": True,
}
