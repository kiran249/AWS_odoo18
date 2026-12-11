# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Stock Adjustment Tier Validation",
    "version": "18.0.1.0.0",
    "summary": "Tier validation for Stock Adjustment Requests",
    "description": """
        Adds a multi-level tier-validation approval workflow to Stock
        Adjustment Requests, following the ImpactPRO approved-budget pattern.

        On approval the stock is applied automatically (handled by the base
        module). Rejection/return sends the request back to draft. All actions
        are recorded in an approval history trail (history.move).
    """,
    "category": "Inventory",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_stock_adjustment_request",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": "tbip_stock_adjustment_tier_validation/static/description/icon.png",
    "data": [
        "views/stock_adjustment_request_views.xml",
        "data/tier_definition_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_stock_adjustment_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
