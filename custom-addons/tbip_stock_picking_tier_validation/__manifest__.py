# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Internal Transfer Tier Validation",
    "version": "18.0.0.7",
    "summary": "Tier validation for Internal Transfer",
    "description": """ This module extends the Internal Transfer functionality to support tier-based
    validation workflows. It enables multi-level
    approvals, controlled validations, and structured
    review processes for Internal Transfer records within IFMIS.
    """,
    "category": "Inventory",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "stock",
        "tbip_inventory_base",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
        "tbip_stock_interwarehouse_transfer"
    ],
    'images': "tbip_stock_picking_tier_validation/static/description/icon.png",
    "data": [
       "views/stock_picking_views.xml",
       "views/stock_adjustment_form_tier.xml",
       "data/tier_definition_data.xml",
       "data/tier_definition_adjustment_data.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_stock_picking_tier_validation/static/src/js/tier_patch.js',
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
