# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Chart Of Account Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier validation for account.account (Chart of Accounts)",
    "description": """ This module extends account.account
    to support tier-based validation workflows. It adds a workflow
    state (draft/pending_approval/approved), injects a header into
    the standard chart-of-accounts form so tier buttons can render,
    and wires in multi-level approvals with history tracking.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "account",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_account_account_tier_validation/static/description/icon.png",
    "data": [
        "views/account_account_views.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_account_account_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
