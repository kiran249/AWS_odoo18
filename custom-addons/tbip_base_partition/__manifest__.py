# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Base Partition",
    "version": "18.0.1.0.2",
    "summary": "Base module that provides the partition method on all models",
    "description": """ This module adds three helper methods available on every
    model: partition(), which splits a recordset into a dictionary of
    value/recordset pairs based on a field path or a function, batch(), which
    yields successive slices of a recordset, and read_per_record(), which
    returns read() results keyed by record id.
    """,
    "category": "Uncategorized",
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
