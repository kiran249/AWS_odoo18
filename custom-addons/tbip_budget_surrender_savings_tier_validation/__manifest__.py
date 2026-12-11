# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Surrender Savings Tier Validation",
    "version": "18.0.0.4",
    "summary": "Tier validation for IFMIS Budget Surrender Savings",
    "description": """ This module extends the IFMIS Budget
    Surrender Savings functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget surrender savings records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_surrender_savings",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_budget_surrender_savings_tier_validation/static/description/icon.png",
    "data": [
        "views/budget_surrender_savings_views.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_surrender_savings_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
