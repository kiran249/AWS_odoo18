# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Distribution T1 Tier Validation",
    "version": "18.0.0.6",
    "summary": "Tier validation for IFMIS budgets",
    "description": """ This module extends the IFMIS Budget Distribution
    functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    'depends': [
        'tbip_budget_distribution',
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_budget_distribution_t1_tier_validation/static/description/icon.png",
    "data": [
       "views/budget_distribution_views.xml",
       "data/tier_definition_data.xml",
    ],
     'assets': {
    'web.assets_backend': [
        'tbip_budget_distribution_t1_tier_validation/static/src/js/tier_patch.js',
    ],
},
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
