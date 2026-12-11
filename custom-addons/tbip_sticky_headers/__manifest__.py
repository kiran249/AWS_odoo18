# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Sticky Headers And Column In List View",
    "version": "18.0.0.3",
    "summary": "Enhance list views with sticky headers and columns",
    "description": """ This module enhances Odoo list views by introducing
    sticky headers and columns. While scrolling through
    long lists, headers and selected columns remain visible,
    improving navigation and readability.
    """,
    "category": "Tools",
   "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "web",
    ],
    "assets": {
        "web.assets_backend": [
            (
                "after",
                "web/static/src/views/list/list_renderer.xml",
                "tbip_sticky_headers/static/src/**/*",
            ),
        ],
    },
    "images": "tbip_sticky_headers/static/description/sticky_header_and_column.png",
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
