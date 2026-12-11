# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Government Guarantee Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier Validation for Government Guarantee",
    "description": """Government Guarantee Tier Validation

                    This module extends the Government Guarantee functionality
                    to support tier-based approval workflows. It enables
                    multi-level approvals, review history, forward/return,
                    and controlled validation of Government Guarantees.
                """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_bill_management",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": [
        "tbip_government_guarantee_tier_validation/static/description/icon.png",
    ],
    "data": [
        "views/government_guarantee_views.xml",
        "data/tier_definition_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_government_guarantee_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}