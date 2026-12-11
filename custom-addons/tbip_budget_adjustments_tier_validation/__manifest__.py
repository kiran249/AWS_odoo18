# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Adjustments Tier Validation",
    "version": "18.0.0.6",
    "summary": "Tier validation for IFMIS Budget Adjustments",
    "description": """ This module extends the IFMIS Budget
    Adjustments functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget adjustment records within IFMIS.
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
    'images': "tbip_budget_adjustments_tier_validation/static/description/icon.png",
    "data": [
        "wizard/reject_wizard_view.xml",
        "security/ir.model.access.csv",
        "views/budget_adjustment_views.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_adjustments_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
