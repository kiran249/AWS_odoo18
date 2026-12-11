# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Revenue Bank Deposit Tier Validation",
    "version": "18.0.0.1",
    "summary": "Tier validation for IFMIS revenue bank deposits",
    "description": """ This module extends the IFMIS Revenue Bank
    Deposit functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for bank deposit records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_revenue_recording",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": "tbip_revenue_bank_deposit_tier_validation/static/description/icon.png",
    "data": [
        "views/revenue_bank_deposit_views.xml",
        "data/tier_definition_data.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
