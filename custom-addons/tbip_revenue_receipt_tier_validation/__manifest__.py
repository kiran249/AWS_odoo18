# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Revenue Receipt Tier Validation",
    "version": "18.0.0.0.2",
    "summary": "Tier validation for IFMIS Revenue Receipt",
    "description": """
        This module extends the IFMIS Revenue Receipt  functionality
        to support tier-based validation workflows for Revenue Receipt .
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "company": "Techno Brain Shared Services Private Limited",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_revenue_recording",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": "tbip_revenue_receipt_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition_data.xml",
        "views/revenue_receipt_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_revenue_receipt_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}