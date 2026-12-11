# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Budget Allocation Parameters Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier validation for IFMIS Budget Allocation Parameters",
    "description": """ This module extends the IFMIS Budget
    Allocation Parameters functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget allocation parameters records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_budget_distribution",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_budget_allocation_parameters_tier_validation/static/description/icon.png",
    "data": [
        "views/budget_allocation_parameters_views.xml",
        "data/tier_definition_data.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
