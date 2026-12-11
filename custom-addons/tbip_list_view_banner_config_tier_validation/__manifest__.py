# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Banner Tier Validation",
    "version": "18.0.0.1",
    "summary": "Tier validation for IFMIS Banner",
    "description": """ This module extends the IFMIS Banner functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for banner records within IFMIS.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_list_view_banner",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward"
    ],
    'images': "tbip_list_view_banner_config_tier_validation/static/description/icon.png",
    "data": [
        "views/list_view_banner_config_views.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_list_view_banner_config_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
