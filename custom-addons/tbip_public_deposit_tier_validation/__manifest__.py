# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Public Deposit Tier Validation",
    "version": "18.0.0.0.2",
    "summary": "Tier validation for IFMIS Public Deposit Tracking",
    "description": """
        This module extends the IFMIS Deposit Tracking functionality
        to support tier-based validation workflows for Public Deposits.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "company": "Techno Brain Shared Services Private Limited",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_deposit_tracking",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": "tbip_deposit_tracking_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition_data.xml",
        "views/public_deposit_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_deposit_tracking_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}