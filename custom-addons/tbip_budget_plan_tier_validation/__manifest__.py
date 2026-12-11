# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Plan Tier Validation",
    "version": "18.0.0.12",
    "summary": "Tier validation for IFMIS budget plans",
    "description": """ This module extends the IFMIS Budget Plan
    management functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget plan records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_plan","tbip_base_tier_validation","tbip_tier_validation_history","tbip_statusbar_time_widget"
    ],
    'images': "tbip_budget_plan_tier_validation/static/description/icon.png",
    "data": [
        "views/budget_plan_view.xml",
        "data/tier_definition_data.xml",
    ],
     'assets': {
        'web.assets_backend': [
            'tbip_budget_plan_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}

