# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Smart Cash Request Tier Validation",
    "version": "18.0.0.0.4",
    "summary": "Tier validation for IFMIS Smart Cash Request",
    "description": """
        This module extends the IFMIS Smart Cash Request functionality
        to support tier-based validation workflows for Smart Cash Request.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "company": "Techno Brain Shared Services Private Limited",
    "maintainer": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_smart_cash",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": "tbip_smart_cash_request_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition_data.xml",
        "views/smart_cash_request_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_smart_cash_request_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}