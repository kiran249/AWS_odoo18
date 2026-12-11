# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Tier1 Ceiling Validation",
    "version": "18.0.0.8",
    "summary": "Tier1 validation for IFMIS budget ceilings",
    "description": """ This module extends the IFMIS Budget ceilings
    management functionality to support tier1-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget ceilings records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_control","tbip_base_tier_validation","tbip_tier_validation_history","tbip_base_tier_validation_forward"
    ],
    'images': "tbip_budget_tier1_ceiling_validation/static/description/icon.png",
    "data": [
        "views/budget_ceiling_tier1.xml",
        "data/tier_definition_data.xml",
        "views/budget_ceiling_tier1_detail_views.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_tier1_ceiling_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}

