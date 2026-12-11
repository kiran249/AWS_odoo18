# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Approved Budget Tier Validation",
    "version": "18.0.0.4",
    "summary": "Tier validation for IFMIS Approved Budgets",
    "description": """ This module extends the IFMIS Approved
    Budget functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for approved budget records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
        "tbip_budget_distribution",
    ],
    'images': "tbip_approved_budget_tier_validation/static/description/icon.png",
    "data": [
        "views/approved_budget_views.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_approved_budget_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
