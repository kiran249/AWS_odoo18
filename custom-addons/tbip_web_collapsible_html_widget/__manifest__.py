# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Collapsible HTML Widget",
    "version": "18.0.0.4",
    "summary": "Collapsible and expandable HTML field widget for Odoo forms",

    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web",
        "html_editor",
    ],
    "images": [
        "tbip_web_collapsible_html_widget/static/description/icon.png",
    ],
    "data": [
        # No backend XML data
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_web_collapsible_html_widget/static/src/css/collapsible_html_field.css",
            "tbip_web_collapsible_html_widget/static/src/xml/collapsible_html_field.xml",
            "tbip_web_collapsible_html_widget/static/src/js/collapsible_html_field.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
