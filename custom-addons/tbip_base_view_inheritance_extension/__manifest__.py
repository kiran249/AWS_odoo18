# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Extended View Inheritance",
    "version": "18.0.1.0.3",
    "summary": "Adds more operators for view inheritance",
    "description": """ This module extends the view inheritance mechanism with
    additional operations on the attributes position: update, which merges a
    dictionary into an existing dict attribute such as context, text_add, which
    injects the old value into a new string, and domain_add, which combines an
    existing domain with a new one using AND or OR.
    """,
    "category": "Hidden/Dependency",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "base",
    ],
    "images": "tbip_account_base/static/description/icon.png",
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
