# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Surrender Tier Validation",
    "version": "18.0.0.4",
    "summary": "Tier validation for IFMIS Budget Surrender",
    "description": """ This module extends the IFMIS Budget Surrender functionality to support tier-based
    validation workflows.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_surrender",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_budget_surrender_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition_data.xml",
        "views/budget_surrender_views.xml"
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_surrender_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
