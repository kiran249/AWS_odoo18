# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Monthly Consolidated Cash Plan Tier Validation",
    "version": "18.0.0.5",
    "summary": "Tier validation for IFMIS budgets",
    "description": """ This module extends the IFMIS Monthly Consolidated Cash Plan
    functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for budget records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_cash_management",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_monthly_consolidated_cash_plan_tier_validation/static/description/icon.png",
    "data": [
       "views/monthly_consolidated_cash_plan_views.xml",
    #    "data/tier_definition_data.xml",
    ],
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
