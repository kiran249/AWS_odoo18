# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Consolidated Budget Allocation Tier Validation",
    "version": "18.0.0.3",
    "summary": "Tier validation for IFMIS Consolidated Budget Allocation",
    "description": """ This module extends the IFMIS Consolidated Budget Allocation functionality to support tier-based
    validation workflows.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_allocation",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_consolidated_budget_allocation_tier_validation/static/description/icon.png",
    "data": [
        "views/consolidated_budget_allocation_views.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_consolidated_allocation_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
