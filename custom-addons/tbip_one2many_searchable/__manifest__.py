# -*- coding: utf-8 -*-
# Copyright (C) Techno Brain Group
{
    "name": "ImpactPRO One2many Searchable",
    "version": "18.0.0.9",
    "summary": "Adds a full SearchBar (Filters, Group By, Favorites) to any One2many field",
    "description": """
    Globally enables Odoo's standard SearchBar (filters, group-by, favorites)
    above every One2many list field in forms — no widget attribute needed.
    Once installed, search/filter/group-by works automatically across all
    forms in the system.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "category": "Technical",
    "depends": [
        "web",
        # "views/budget_row.xml"
    ],
    "data": [],
    "assets": {
        "web.assets_backend": [
            "tbip_one2many_searchable/static/src/css/one2many_searchable.css",
            "tbip_one2many_searchable/static/src/xml/one2many_searchable.xml",
            "tbip_one2many_searchable/static/src/js/one2many_searchable.js",
        ],
    },
    "images": "/tbip_one2many_searchable/static/description/icon.png",
    "installable": True,
    "auto_install": False,
    "license": "LGPL-3",
}
