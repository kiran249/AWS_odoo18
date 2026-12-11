# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Supplimentary Tier Validation",
    "version": "18.0.0.6",
    "summary": "Tier validation for IFMIS Budget Supplimentary",
    "description": """ This module extends the IFMIS Budget
    Supplimentary functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget supplimentary records within IFMIS.
    """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_supplimentary",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_budget_supplimentary_tier_validation/static/description/icon.png",
    "data": [
        "wizard/reject_wizard_view.xml",
        "views/budget_supplimentary_views.xml",
        "data/tier_definition_data.xml",
        "security/ir.model.access.csv",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_supplimentary_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
