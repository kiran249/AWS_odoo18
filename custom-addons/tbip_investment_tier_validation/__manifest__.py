# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Investment Registration Tier Validation",
    "version": "18.0.0.1",
    "summary": "Tier Validation for Investment Registration",
    "description": """Investment Registration Tier Validation

                    This module extends the Investment Registration functionality
                    to support tier-based approval workflows. It enables
                    multi-level approvals, review history, forward/return,
                    and controlled validation of Investment Registrations.
                """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_investment_registration",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": [
        "tbip_investment_tier_validation/static/description/icon.png",
    ],
    "data": [
        "views/investment_registration_views.xml",
        "data/tier_definition_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_investment_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}