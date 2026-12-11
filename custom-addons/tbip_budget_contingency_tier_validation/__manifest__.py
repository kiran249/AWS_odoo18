# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Contingency Tier Validation",
    "version": "18.0.0.0.6",
    "summary": "Tier validation for IFMIS Budget Contingency",
    "description": """ This module extends the IFMIS Budget Contingency functionality to support tier-based
    validation workflows.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_contingency",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_budget_contingency_tier_validation/static/description/icon.png",
    "data": [
        "data/tier_definition_data.xml",
        "views/budget_contingency_views.xml"
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_contingency_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
