{
    "name": "ImpactPRO Hard Lock Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier validation for fiscal year hard lock dates",
    "description": """ This module extends the Hard Lock To Date
    (account.hard.lock) model to support tier-based validation
    workflows. A hard lock only takes effect once every tier has
    approved it, and keeps a full approval history.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
        "tbip_account_lock_date",
    ],
    "images": ["static/description/icon.png"],
    "data": [
        "views/account_hard_lock_views.xml",
        "data/tier_definition_data.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
