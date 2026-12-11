# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Tier Validation",
    "version": "18.0.0.8",
    "summary": "Tier validation for IFMIS budgets",
    "description": """ This module extends the IFMIS Budget
    management functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_control",
        "tbip_base_tier_validation","tbip_tier_validation_history"
    ],
    'images': "tbip_budget_tier_validation/static/description/icon.png",
    "data": [
        "views/budget_budget_views.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
