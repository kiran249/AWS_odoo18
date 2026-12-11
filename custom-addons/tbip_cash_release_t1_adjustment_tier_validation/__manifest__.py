# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Cash Release T1 Adjustment Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier validation for Cash Release T1 Adjustment",
    "description": """ This module extends the Cash Release Plans to support tier-based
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
    'images': "tbip_cash_release_t1_adjustment_tier_validation/static/description/icon.png",
    "data": [
       "views/cash_release_t1_adjustment_views.xml",
    #    "data/tier_definition_data.xml",
    ],
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
