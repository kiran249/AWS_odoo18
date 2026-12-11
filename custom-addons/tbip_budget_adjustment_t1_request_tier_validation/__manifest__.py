# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Adjustment T1 Request Tier Validation",
    "version": "18.0.0.1",
    "summary": "Tier validation for IFMIS Budget Adjustment T1 Request",
    "description": """ This module extends the IFMIS Budget
    Adjustment T1 functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget adjustment T1 records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_adjustments",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_budget_adjustment_t1_request_tier_validation/static/description/icon.png",
    "data": [      
        "data/tier_definition_data.xml",
        "views/budget_adjustment_t1_request_views.xml",
        
        
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_adjustment_t1_request_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
