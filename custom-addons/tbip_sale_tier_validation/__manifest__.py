# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Sale Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier validation for Sale Orders",
    "category": "Sales",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "auto_install": False,
    "depends": [
        "sale",
        "tbip_base",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    'images': "tbip_sale_tier_validation/static/description/icon.png",
    "data": [
        "views/sale_order_view.xml",
        "data/tier_definition_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_sale_tier_validation/static/src/js/tier_patch.js',
        ],
    },
}
